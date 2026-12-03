/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.querystore.events;

import static org.junit.Assert.assertNotSame;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.openmrs.api.context.Context;
import org.openmrs.module.querystore.api.QueryStoreService;
import org.openmrs.module.querystore.api.impl.QueryStoreServiceImpl;
import org.openmrs.test.BaseModuleContextSensitiveTest;

/**
 * The merge reconcile's service lookup, in the module's own Spring context: the production listener
 * reaches the bare {@link QueryStoreServiceImpl}, as the sync indexer does, not the service proxy whose
 * {@code @Authorized} gate would refuse a caller without the reindex privilege.
 */
public class CoreServiceEventListenerWiringTest extends BaseModuleContextSensitiveTest {

	@Test
	public void theMergeReconcile_reachesTheBareService_soItRunsWhateverTheCallersPrivileges() {
		CoreServiceEventListener listener = Context.getRegisteredComponent("querystore.events.listener",
		    CoreServiceEventListener.class);

		QueryStoreService service = listener.queryStoreService();
		assertTrue(service instanceof QueryStoreServiceImpl);
		assertNotSame("not the authorization proxy", Context.getService(QueryStoreService.class), service);

		Context.logout();
		// No backend is wired in this context, so it returns at once; through the proxy it would throw.
		service.reindexAfterMerge("00000000-0000-0000-0000-000000000000");
	}
}
