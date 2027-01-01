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

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;

/**
 * Shared executor for the events-first sync pipeline (ADR Decision 12). The events consumer's
 * after-commit dispatcher hands projection tasks here so indexing runs off the clinical request
 * thread, after the originating transaction has committed. Pool size is two threads — enough headroom to overlap
 * one embedding with the next document's submission, but no wider because the default ONNX
 * embedder's {@code embed} is {@code synchronized} (a larger pool would just queue against the
 * embedder's monitor).
 *
 * <p>Wired as a Spring bean with {@code init-method="start"} and {@code destroy-method="stop"} so
 * the executor's lifecycle tracks the module's. Failures inside submitted tasks are caught and
 * logged at the dispatcher, never here — this class is a plain executor wrapper.
 */
public class SyncExecutor {

	private static final Log log = LogFactory.getLog(SyncExecutor.class);

	/** Drain timeout on shutdown. Indexing tasks are short (one embed + one upsert, < 1s under the
	 *  default ONNX embedder); 30s tolerates an in-flight task without stalling module unload more
	 *  than a redeploy can afford. Tasks dropped on timeout are eventually re-projected by the
	 *  bootstrap. */
	private static final long SHUTDOWN_TIMEOUT_SECONDS = 30L;

	private final int poolSize;

	private final AtomicInteger nextLane = new AtomicInteger(0);

	private ExecutorService[] lanes;

	public SyncExecutor() {
		this(2);
	}

	SyncExecutor(int poolSize) {
		if (poolSize < 1) {
			throw new IllegalArgumentException("poolSize must be at least 1: " + poolSize);
		}
		this.poolSize = poolSize;
	}

	public void start() {
		ThreadFactory factory = new ThreadFactory() {
			private final AtomicInteger n = new AtomicInteger(1);

			@Override
			public Thread newThread(Runnable r) {
				Thread t = new Thread(r, "querystore-sync-" + n.getAndIncrement());
				t.setDaemon(true);
				return t;
			}
		};
		// One single-thread lane per worker so tasks carrying the same orderingKey run strictly
		// in submission order (preventing a fast delete from overtaking a slow embed+upsert for
		// the same resource_uuid — issue #67) while unrelated keys still run concurrently.
		lanes = new ExecutorService[poolSize];
		for (int i = 0; i < poolSize; i++) {
			lanes[i] = Executors.newSingleThreadExecutor(factory);
		}
	}

	/**
	 * Shuts the pool down with a bounded drain. Dispatched tasks run inside daemon threads spawned
	 * by {@code Daemon.runInDaemonThreadAndWait} (see {@code AfterCommitDispatcher}); on forced
	 * {@code shutdownNow()} the pool thread's wait is interrupted but the daemon thread is NOT
	 * — its work continues against potentially-closing backend writers and may throw
	 * {@code AlreadyClosedException}, and on a Tomcat redeploy the leaked daemon thread holds the
	 * old classloader until it exits naturally. The window is bounded by SHUTDOWN_TIMEOUT_SECONDS;
	 * proper interrupt-propagation to the daemon thread is a follow-up tied to the broader
	 * sync-shutdown coordination (ADR Decision 12 open).
	 */
	public void stop() {
		if (lanes == null) {
			return;
		}
		for (ExecutorService lane : lanes) {
			lane.shutdown();
		}
		long deadlineNanos = System.nanoTime() + TimeUnit.SECONDS.toNanos(SHUTDOWN_TIMEOUT_SECONDS);
		try {
			for (ExecutorService lane : lanes) {
				if (lane.isTerminated()) {
					continue;
				}
				long remainingNanos = deadlineNanos - System.nanoTime();
				if (remainingNanos <= 0 || !lane.awaitTermination(remainingNanos, TimeUnit.NANOSECONDS)) {
					log.warn("SyncExecutor did not drain within " + SHUTDOWN_TIMEOUT_SECONDS
					        + "s; outstanding tasks are dropped and any in-flight daemon thread will"
					        + " continue against potentially-closing writers (see stop() javadoc)");
					for (ExecutorService remaining : lanes) {
						remaining.shutdownNow();
					}
					return;
				}
			}
		}
		catch (InterruptedException ie) {
			Thread.currentThread().interrupt();
			for (ExecutorService lane : lanes) {
				lane.shutdownNow();
			}
		}
	}

	public void submit(Runnable task) {
		submitToLane(null, task);
	}

	/**
	 * Submits {@code task} onto the lane determined by {@code orderingKey}. Tasks sharing a non-null
	 * {@code orderingKey} are guaranteed to execute sequentially in submission order.
	 */
	public void submit(String orderingKey, Runnable task) {
		if (orderingKey == null) {
			submit(task);
			return;
		}
		submitToLane(orderingKey, task);
	}

	private void submitToLane(String orderingKey, Runnable task) {
		if (lanes == null || lanes[0].isShutdown()) {
			log.warn("SyncExecutor is shut down; dropping projection task");
			return;
		}
		int index = orderingKey != null
		        ? (orderingKey.hashCode() & Integer.MAX_VALUE) % lanes.length
		        : (nextLane.getAndIncrement() & Integer.MAX_VALUE) % lanes.length;
		try {
			lanes[index].submit(task);
		}
		catch (RejectedExecutionException e) {
			log.warn("SyncExecutor is shut down; dropping projection task");
		}
	}
}
