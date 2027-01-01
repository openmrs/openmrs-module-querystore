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

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

import org.junit.After;
import org.junit.Test;

public class SyncExecutorTest {

	private SyncExecutor executor;

	@After
	public void tearDown() {
		if (executor != null) {
			executor.stop();
		}
	}

	@Test
	public void submit_runsTaskOnPool() throws InterruptedException {
		executor = new SyncExecutor(1);
		executor.start();
		CountDownLatch ran = new CountDownLatch(1);
		executor.submit(ran::countDown);
		assertTrue("task ran within timeout", ran.await(2, TimeUnit.SECONDS));
	}

	@Test
	public void submit_afterStop_isDroppedNotThrown() {
		// Dropping is fine: the bootstrap re-projection path catches up missed writes per ADR
		// Decision 12, and silently dropping in shutdown beats raising into the clinical thread.
		executor = new SyncExecutor(1);
		executor.start();
		executor.stop();
		executor.submit(() -> {
			throw new AssertionError("should not have run");
		});
	}

	@Test
	public void submit_sameOrderingKey_runsSequentiallyInSubmissionOrder() throws InterruptedException {
		executor = new SyncExecutor(2);
		executor.start();
		CountDownLatch firstStarted = new CountDownLatch(1);
		CountDownLatch releaseFirst = new CountDownLatch(1);
		List<String> order = Collections.synchronizedList(new ArrayList<String>());

		executor.submit("drug_order:o-1", () -> {
			firstStarted.countDown();
			try {
				releaseFirst.await(2, TimeUnit.SECONDS);
			}
			catch (InterruptedException e) {
				Thread.currentThread().interrupt();
			}
			order.add("first");
		});
		assertTrue("first task started", firstStarted.await(2, TimeUnit.SECONDS));

		// Second task for the same key must queue behind the first instead of overtaking it on
		// the other worker thread.
		CountDownLatch secondDone = new CountDownLatch(1);
		executor.submit("drug_order:o-1", () -> {
			order.add("second");
			secondDone.countDown();
		});

		// Unrelated key on the other lane proceeds without waiting for the blocked key.
		CountDownLatch otherLaneDone = new CountDownLatch(1);
		executor.submit("drug_order:o-2", otherLaneDone::countDown);
		assertTrue("different orderingKey runs on the other lane",
		    otherLaneDone.await(2, TimeUnit.SECONDS));

		assertEquals("second task must not finish before first completes",
		    Collections.emptyList(), order);

		releaseFirst.countDown();
		assertTrue("second task completed after first released", secondDone.await(2, TimeUnit.SECONDS));
		assertEquals(Arrays.asList("first", "second"), order);
	}
}
