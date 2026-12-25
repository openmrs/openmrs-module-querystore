/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.querystore.sync;

import java.util.concurrent.atomic.AtomicReference;
import java.util.function.Supplier;

import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;
import org.openmrs.api.context.Daemon;
import org.openmrs.module.DaemonToken;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

/**
 * Hands a projection task to the {@link SyncExecutor} once the originating transaction has
 * committed, so indexing never runs against uncommitted state and never blocks the clinical
 * request thread (ADR Decision 12). When no transaction is active the task is
 * submitted immediately; at-least-once semantics still hold via the bootstrap reconciliation path.
 *
 * <p>Failures inside the dispatched task are caught and logged here. The aspect's contract per the
 * ADR is "log and swallow"; per-document failures must never bubble back to the clinical thread
 * (which has already returned anyway) and must not poison subsequent dispatches.
 *
 * <p><b>Thread context.</b> {@link SyncExecutor}'s worker threads do not carry an OpenMRS
 * {@code UserContext}, but the dispatched indexer transitively reads global properties (the
 * configured embedding provider bean, then its model/vocab paths) and so requires one. We resolve
 * that here by handing the actual task to {@link Daemon#runInDaemonThreadAndWait} from inside the
 * pool thread once a {@link DaemonToken} has been wired in. The pool thread blocks until the
 * daemon thread completes, preserving the executor's bounded-concurrency contract; without the
 * token (unit tests that drive the runnable directly) the task is run inline so existing
 * assertions still observe side effects.
 */
public class AfterCommitDispatcher {

	private static final Log log = LogFactory.getLog(AfterCommitDispatcher.class);

	private final SyncExecutor executor;

	private volatile DaemonToken daemonToken;

	public AfterCommitDispatcher(SyncExecutor executor) {
		this.executor = executor;
	}

	/**
	 * Wired by {@link org.openmrs.module.querystore.QueryStoreActivator} once the module receives
	 * its token. Volatile so tasks already in the pool see the update without an extra publish.
	 */
	public void setDaemonToken(DaemonToken token) {
		this.daemonToken = token;
	}

	public void dispatch(Runnable task) {
		dispatch(null, task);
	}

	/**
	 * Submits {@code task} to {@link SyncExecutor} under {@code orderingKey} after the active
	 * transaction commits, preserving FIFO execution order among tasks sharing that key.
	 */
	public void dispatch(String orderingKey, Runnable task) {
		if (TransactionSynchronizationManager.isSynchronizationActive()) {
			Runnable guarded = wrap(task);
			TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
				@Override
				public void afterCommit() {
					submitToExecutor(orderingKey, guarded);
				}
			});
		} else {
			dispatchAfterCommit(orderingKey, task);
		}
	}

	/**
	 * Submits {@code task} directly to {@link SyncExecutor} under {@code orderingKey} without
	 * registering a transaction synchronization. Use only when the caller is already executing
	 * after commit (for example, from inside a {@link #dispatchPrepared} callback, while Spring's
	 * synchronization is still active until cleanup).
	 */
	public void dispatchAfterCommit(String orderingKey, Runnable task) {
		submitToExecutor(orderingKey, wrap(task));
	}

	/**
	 * Runs {@code prepare} on the committing thread right after the commit, while the entities still
	 * hold what was committed and the session is open, and submits the task it returns to the pool.
	 * Serialization belongs in {@code prepare}: a task that read the entity later on the pool thread
	 * could see a change a later transaction made and rolled back. Outside a transaction, {@code
	 * prepare} runs at once.
	 */
	public void dispatchPrepared(Supplier<Runnable> prepare) {
		dispatchPrepared(null, prepare);
	}

	/**
	 * Keyed variant of {@link #dispatchPrepared(Supplier)} whose prepared task runs sequentially
	 * with other tasks sharing {@code orderingKey}.
	 */
	public void dispatchPrepared(String orderingKey, Supplier<Runnable> prepare) {
		if (TransactionSynchronizationManager.isSynchronizationActive()) {
			TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
				@Override
				public void afterCommit() {
					Runnable task = prepared(prepare);
					if (task != null) {
						dispatchAfterCommit(orderingKey, task);
					}
				}
			});
		} else {
			Runnable task = prepared(prepare);
			if (task != null) {
				dispatch(orderingKey, task);
			}
		}
	}

	private void submitToExecutor(String orderingKey, Runnable guarded) {
		if (orderingKey == null) {
			executor.submit(guarded);
		} else {
			executor.submit(orderingKey, guarded);
		}
	}

	private static Runnable prepared(Supplier<Runnable> prepare) {
		try {
			return prepare.get();
		}
		catch (RuntimeException e) {
			log.warn("After-commit projection could not be prepared; swallowing per ADR Decision 12", e);
			return null;
		}
	}

	private Runnable wrap(Runnable task) {
		return () -> {
			try {
				runWithDaemonContext(task);
			}
			catch (RuntimeException e) {
				// Log and swallow: events-first sync is best-effort per ADR Decision 12. The
				// conditional-upsert-by-version invariant (ADR Decision 3) means a missed
				// projection is corrected by the next save or the bootstrap pass — neither
				// overwrites the freshest document.
				log.warn("After-commit projection task failed; swallowing per ADR Decision 12", e);
			}
		};
	}

	/**
	 * Visible for testing. Production path: the dispatched task ran on a {@link SyncExecutor}
	 * pool thread which has no OpenMRS Context, so we hand the actual work to
	 * {@link Daemon#runInDaemonThreadAndWait} which sets up a daemon-user {@code UserContext} on
	 * a fresh thread and joins. Tests that haven't wired a token (and don't need a Context for
	 * their assertions) get inline execution as a fall-through.
	 *
	 * <p>{@code runInDaemonThreadAndWait} does not surface throwables from the spawned daemon
	 * thread to the caller: on platforms whose implementation wraps the work in a
	 * {@code Future.get()} the {@code ExecutionException} is caught and discarded; on platforms
	 * that use {@code thread.join()} the daemon's exception only reaches the JVM's
	 * {@code UncaughtExceptionHandler}. Either way, without the per-task capture below an
	 * embedder failure inside the daemon would be invisible to {@link #wrap(Runnable)}'s
	 * log-and-swallow guard — the warn-log operators rely on to spot poison documents would be
	 * silently disabled. Capture the exception on the daemon side and rethrow on the pool thread
	 * so the diagnostic chain still fires.
	 */
	void runWithDaemonContext(Runnable task) {
		DaemonToken token = this.daemonToken;
		if (token == null) {
			task.run();
			return;
		}
		AtomicReference<RuntimeException> failure = new AtomicReference<>();
		daemonExecutor.execute(() -> {
			try {
				task.run();
			}
			catch (RuntimeException re) {
				failure.set(re);
			}
		}, token);
		RuntimeException re = failure.get();
		if (re != null) {
			throw re;
		}
	}

	/**
	 * Test seam over {@link Daemon#runInDaemonThreadAndWait}: the static call cannot be stubbed
	 * cleanly without PowerMock, so the dispatcher routes through this functional interface and
	 * tests substitute it via {@link #setDaemonExecutorForTest}. Production keeps the default
	 * (the platform's daemon runner); tests can simulate platform-swallow behaviour and pin
	 * {@link #runWithDaemonContext}'s capture-rethrow logic against it.
	 */
	@FunctionalInterface
	interface DaemonExecutor {
		void execute(Runnable task, DaemonToken token);
	}

	private volatile DaemonExecutor daemonExecutor = Daemon::runInDaemonThreadAndWait;

	void setDaemonExecutorForTest(DaemonExecutor executor) {
		this.daemonExecutor = executor;
	}
}
