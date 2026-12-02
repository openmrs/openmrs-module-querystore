/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.querystore.bootstrap;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import java.time.Instant;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import org.junit.Before;
import org.junit.Test;
import org.openmrs.module.querystore.api.QueryStoreService;
import org.openmrs.module.querystore.backend.BackendStore;
import org.openmrs.module.querystore.backend.BackendStoreSelector;
import org.openmrs.module.querystore.embedding.EmbeddingProvider;
import org.openmrs.module.querystore.embedding.EmbeddingProviderClosedException;
import org.openmrs.module.querystore.model.QueryDocument;
import org.openmrs.module.querystore.serialization.ClinicalRecordSerializer;
import org.openmrs.module.querystore.spi.ResourceTypeProvider;

public class BootstrapServiceImplTest {

	private BootstrapServiceImpl service;

	private InMemoryDao dao;

	@Before
	public void setUp() {
		service = new BootstrapServiceImpl();
		dao = new InMemoryDao();
		service.setProgressDao(dao);
		service.setQueryStoreService(new NullQueryStoreService());
		service.setEmbeddingProvider(new ZeroEmbedder());
		// Tests run without a live OpenMRS Spring context; pinning an empty provider list keeps
		// discovery off the Context.getRegisteredComponents path. Tests exercising providers
		// override this with their own list.
		service.setProvidersOverride(Collections.<ResourceTypeProvider>emptyList());
		// Match the providersOverride discipline for the backend-identity lookup: production wires a
		// BackendStoreSelector; tests must install a supplier (or a real selector) so the dispatcher
		// can compare stored vs current. A constant default is fine when the test doesn't care about
		// backend semantics — tests exercising the mismatch path override this with their own value.
		service.setBackendNameSupplierOverride(() -> "test-backend");
	}

	@Test
	public void bootstrap_iteratesEveryRegisteredType() {
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		EmptyPageBootstrapper enc = new EmptyPageBootstrapper("encounter");
		service.setBootstrappers(Arrays.asList(obs, enc));

		service.bootstrap();

		assertEquals(1, obs.fetchCount);
		assertEquals(1, enc.fetchCount);
		assertEquals(BootstrapStatus.COMPLETED, dao.find("obs").getStatus());
		assertEquals(BootstrapStatus.COMPLETED, dao.find("encounter").getStatus());
	}

	@Test
	public void bootstrap_typeSpecific_runsOnlyMatchingBootstrapper() {
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		EmptyPageBootstrapper enc = new EmptyPageBootstrapper("encounter");
		service.setBootstrappers(Arrays.asList(obs, enc));

		service.bootstrap("encounter");

		assertEquals(0, obs.fetchCount);
		assertEquals(1, enc.fetchCount);
	}

	@Test
	public void bootstrap_unknownType_throws() {
		service.setBootstrappers(Collections.singletonList(new EmptyPageBootstrapper("obs")));
		try {
			service.bootstrap("nope");
			fail("expected IllegalArgumentException");
		}
		catch (IllegalArgumentException expected) {
			assertTrue(expected.getMessage().contains("nope"));
		}
	}

	@Test
	public void bootstrap_perTypeFailureDoesNotAbortRemaining() {
		EmptyPageBootstrapper failing = new EmptyPageBootstrapper("obs");
		failing.failure = new RuntimeException("boom");
		EmptyPageBootstrapper ok = new EmptyPageBootstrapper("encounter");
		service.setBootstrappers(Arrays.asList(failing, ok));

		service.bootstrap();

		assertEquals("failing bootstrapper was attempted", 1, failing.fetchCount);
		assertEquals("non-failing bootstrapper still ran after the failure", 1, ok.fetchCount);
		assertEquals(BootstrapStatus.FAILED, dao.find("obs").getStatus());
		assertEquals(BootstrapStatus.COMPLETED, dao.find("encounter").getStatus());
	}

	@Test
	public void bootstrap_closedEmbeddingProviderAbortsRemaining() {
		// A stop closes the embedding provider under a running bootstrap. Carrying on would mark every
		// later type with records to embed FAILED, previously COMPLETED ones included.
		EmptyPageBootstrapper interrupted = new EmptyPageBootstrapper("obs");
		interrupted.failure = new EmbeddingProviderClosedException();
		EmptyPageBootstrapper next = new EmptyPageBootstrapper("encounter");
		service.setBootstrappers(Arrays.asList(interrupted, next));

		try {
			service.bootstrap();
			fail("expected EmbeddingProviderClosedException");
		}
		catch (EmbeddingProviderClosedException expected) {
		}

		assertEquals(BootstrapStatus.FAILED, dao.find("obs").getStatus());
		assertEquals("the next type never ran", 0, next.fetchCount);
		assertNull("and its progress row was left alone", dao.find("encounter"));
	}

	@Test
	public void bootstrap_resumesFromPersistedProgress() {
		BootstrapProgress prior = new BootstrapProgress("obs");
		prior.setCursorUuid("z");
		prior.setCursorDateChanged(Instant.parse("2025-03-15T09:00:00Z"));
		prior.setDocumentsIndexed(42);
		prior.setBackend("lucene");
		dao.store.put("obs", prior);
		service.setBackendNameSupplierOverride(() -> "lucene");
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		service.setBootstrappers(Collections.singletonList(obs));

		service.bootstrap("obs");

		assertEquals("the persisted cursor uuid was passed into the first fetchPage call",
		        "z", obs.lastAfterUuid);
		assertEquals("the persisted cursor timestamp was passed into the first fetchPage call",
		        Instant.parse("2025-03-15T09:00:00Z"), obs.lastAfterDateChanged);
		assertEquals("documents_indexed preserved across resume",
		        42, dao.find("obs").getDocumentsIndexed());
	}

	@Test
	public void bootstrap_resetsCursorWhenBackendChanges() {
		// A querystore.backend GP flip leaves the new backend's storage empty but inherits the old
		// backend's cursor. Without a reset, the loop reports "completed" against an empty index —
		// the silent-data-loss class of bug. The dispatcher must reset the row on mismatch.
		BootstrapProgress prior = new BootstrapProgress("obs");
		prior.setStatus(BootstrapStatus.COMPLETED);
		prior.setCursorUuid("z");
		prior.setCursorDateChanged(Instant.parse("2025-03-15T09:00:00Z"));
		prior.setDocumentsIndexed(42);
		prior.setBackend("elasticsearch");
		dao.store.put("obs", prior);
		service.setBackendNameSupplierOverride(() -> "lucene");
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		service.setBootstrappers(Collections.singletonList(obs));

		service.bootstrap("obs");

		assertNull("cursor uuid cleared so the new backend re-scans from the start", obs.lastAfterUuid);
		assertNull("cursor timestamp cleared so the new backend re-scans from the start",
		        obs.lastAfterDateChanged);
		BootstrapProgress reloaded = dao.find("obs");
		assertEquals("documents_indexed reset on backend change", 0, reloaded.getDocumentsIndexed());
		assertEquals("backend identity updated to the current one", "lucene", reloaded.getBackend());
	}

	@Test
	public void resyncType_forcesFullReWalkOfCompletedType() {
		// A drifted type is typically COMPLETED with its cursor at the end, so bootstrap("obs") would
		// resume from that cursor — a near no-op (see bootstrap_resumesFromPersistedProgress). resyncType
		// must instead reset the cursor and re-walk from the start, revisiting records the original scan
		// skipped/lost before the cursor. Same backend here, so forceRestart is the only reset trigger.
		BootstrapProgress prior = new BootstrapProgress("obs");
		prior.setStatus(BootstrapStatus.COMPLETED);
		prior.setCursorUuid("z");
		prior.setCursorDateChanged(Instant.parse("2025-03-15T09:00:00Z"));
		prior.setDocumentsIndexed(42);
		prior.setBackend("lucene");
		dao.store.put("obs", prior);
		service.setBackendNameSupplierOverride(() -> "lucene");
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		service.setBootstrappers(Collections.singletonList(obs));

		service.resyncType("obs");

		assertNull("resyncType clears the cursor uuid so the type re-walks from the start", obs.lastAfterUuid);
		assertNull("resyncType clears the cursor timestamp so the type re-walks from the start",
		        obs.lastAfterDateChanged);
		assertEquals("documents_indexed reset for the re-walk", 0, dao.find("obs").getDocumentsIndexed());
		assertEquals(BootstrapStatus.COMPLETED, dao.find("obs").getStatus());
	}

	@Test
	public void resyncType_clearsTheEarlierCompletionWhileItReWalks() {
		// A read counts a RUNNING type as complete only while its row still carries an earlier
		// completion, which is what a restart's top-up looks like. A resync rewrites the type, so the
		// row it walks under must have that completion cleared, or reads would accept it mid-rewrite.
		BootstrapProgress prior = new BootstrapProgress("obs");
		prior.setStatus(BootstrapStatus.COMPLETED);
		prior.setCompletedAt(Instant.parse("2026-10-20T23:11:08Z"));
		prior.setBackend("lucene");
		dao.store.put("obs", prior);
		service.setBackendNameSupplierOverride(() -> "lucene");
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		final List<Instant> completedAtDuringWalk = new ArrayList<>();
		obs.onFetch = type -> completedAtDuringWalk.add(dao.find(type).getCompletedAt());
		service.setBootstrappers(Collections.singletonList(obs));

		service.resyncType("obs");

		assertEquals(Collections.singletonList((Instant) null), completedAtDuringWalk);
	}

	@Test
	public void resyncType_unknownType_throws() {
		service.setBootstrappers(Collections.singletonList(new EmptyPageBootstrapper("obs")));
		try {
			service.resyncType("nosuch");
			fail("expected IllegalArgumentException for an unknown resource type");
		}
		catch (IllegalArgumentException expected) {
			assertTrue(expected.getMessage().contains("nosuch"));
		}
	}

	@Test
	public void getResourceTypeNames_listsRegisteredTypes() {
		service.setBootstrappers(Arrays.asList(new EmptyPageBootstrapper("obs"),
		        new EmptyPageBootstrapper("encounter")));
		assertTrue("registered core bootstrapper types are listed",
		        service.getResourceTypeNames().containsAll(Arrays.asList("obs", "encounter")));
	}

	@Test
	public void getStatusReport_doesNotCountARowAnotherBackendCompleted() {
		BootstrapProgress prior = new BootstrapProgress("obs");
		prior.setStatus(BootstrapStatus.COMPLETED);
		prior.setCompletedAt(Instant.parse("2025-03-15T09:00:00Z"));
		prior.setBackend("elasticsearch");
		dao.store.put("obs", prior);
		service.setBootstrappers(Collections.singletonList(new EmptyPageBootstrapper("obs")));

		service.setBackendNameSupplierOverride(() -> "lucene");
		assertFalse(service.getStatusReport().isProjected());
		service.setBackendNameSupplierOverride(() -> "elasticsearch");
		assertTrue(service.getStatusReport().isProjected());
	}

	@Test
	public void bootstrap_resetsCursorWhenStoredBackendIsNull() {
		// Rows written before the backend column existed carry null. Treat them as mismatched so
		// one re-bootstrap follows the schema migration; otherwise we'd inherit a cursor that the
		// silent-no-op bug may have advanced past records that were never persisted.
		BootstrapProgress prior = new BootstrapProgress("obs");
		prior.setStatus(BootstrapStatus.COMPLETED);
		prior.setCursorUuid("z");
		prior.setCursorDateChanged(Instant.parse("2025-03-15T09:00:00Z"));
		prior.setDocumentsIndexed(42);
		// backend is null — simulates a row migrated from changeset -1.
		dao.store.put("obs", prior);
		service.setBackendNameSupplierOverride(() -> "lucene");
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		service.setBootstrappers(Collections.singletonList(obs));

		service.bootstrap("obs");

		assertNull(obs.lastAfterUuid);
		assertNull(obs.lastAfterDateChanged);
		assertEquals("lucene", dao.find("obs").getBackend());
	}

	@Test
	public void bootstrap_failsFastWhenBackendIdentityNotWired() {
		// Production must always wire BackendStoreSelector; a silently-null answer would let one
		// dispatch stamp the row with null and the next properly-wired dispatch would reset
		// spuriously. Tests that don't care about backend identity install a constant supplier
		// (see setUp). Detecting the missing wiring loudly here surfaces the gap in the activator's
		// daemon thread instead of corrupting progress rows.
		BootstrapServiceImpl bare = new BootstrapServiceImpl();
		bare.setProgressDao(new InMemoryDao());
		bare.setQueryStoreService(new NullQueryStoreService());
		bare.setEmbeddingProvider(new ZeroEmbedder());
		bare.setProvidersOverride(Collections.<ResourceTypeProvider>emptyList());
		bare.setBootstrappers(Collections.singletonList(new EmptyPageBootstrapper("obs")));

		try {
			bare.bootstrap("obs");
			fail("expected IllegalStateException because no BackendStoreSelector or supplier override was installed");
		}
		catch (IllegalStateException expected) {
			assertTrue("error message should point to the wiring options",
			        expected.getMessage().contains("BackendStoreSelector")
			                && expected.getMessage().contains("setBackendNameSupplierOverride"));
		}
	}

	@Test
	public void bootstrap_stampsBackendOnFreshRow() {
		// A first-ever run for this resource type creates the row from scratch; the backend
		// identity must land on it so a subsequent GP flip is detectable.
		service.setBackendNameSupplierOverride(() -> "lucene");
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		service.setBootstrappers(Collections.singletonList(obs));

		service.bootstrap("obs");

		assertEquals("lucene", dao.find("obs").getBackend());
	}

	@Test
	public void getStatus_byType_delegatesToDao() {
		BootstrapProgress p = new BootstrapProgress("obs");
		p.setDocumentsIndexed(7);
		dao.store.put("obs", p);

		BootstrapProgress out = service.getStatus("obs");
		assertEquals(7, out.getDocumentsIndexed());
	}

	@Test
	public void getStatus_all_delegatesToDao() {
		dao.store.put("obs", new BootstrapProgress("obs"));
		dao.store.put("encounter", new BootstrapProgress("encounter"));

		List<BootstrapProgress> all = service.getStatus();
		assertEquals(2, all.size());
	}

	@Test
	public void getDrift_composesCoreCountFromBootstrapperAndIndexedCountFromBackend() {
		// The whole point of getDrift is the per-type pairing: coreCount comes from the bootstrapper
		// (countIndexable), indexedCount from the live backend (countByType), keyed by the SAME resource
		// type. This pins that wiring against a swap/crossed-key regression and the -1 "unknown" path.
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		obs.indexableCount = 100;
		EmptyPageBootstrapper enc = new EmptyPageBootstrapper("encounter");
		enc.indexableCount = -1; // a non-Hibernate bootstrapper that cannot count its core rows
		service.setBootstrappers(Arrays.asList(obs, enc));

		Map<String, Long> indexed = new HashMap<>();
		indexed.put("obs", 90L);
		indexed.put("encounter", 42L);
		final BackendStore backend = new CountingBackendStore(indexed);
		service.setBackendSelector(new BackendStoreSelector(Collections.<String, BackendStore> emptyMap()) {
			@Override
			public BackendStore getStore() {
				return backend;
			}
		});

		Map<String, DriftReport.TypeDrift> byType = new HashMap<>();
		for (DriftReport.TypeDrift t : service.getDrift().getTypes()) {
			byType.put(t.getResourceType(), t);
		}
		assertEquals("a row per registered type", 2, byType.size());

		DriftReport.TypeDrift obsDrift = byType.get("obs");
		assertEquals("core count from the obs bootstrapper", 100, obsDrift.getCoreCount());
		assertEquals("indexed count from the backend, keyed by obs", 90, obsDrift.getIndexedCount());
		assertEquals(Long.valueOf(10), obsDrift.getDrift());

		DriftReport.TypeDrift encDrift = byType.get("encounter");
		assertEquals("unknown core count propagates as -1", -1, encDrift.getCoreCount());
		assertEquals(42, encDrift.getIndexedCount());
		assertNull("drift is uncomputable when the core count is unknown", encDrift.getDrift());
	}

	@Test
	public void getDrift_isolatesAFailingCount_andStillReportsTheHealthyTypes() {
		// A detection endpoint is most useful exactly when something is unhealthy, so one type's count
		// blowing up (an unexpected backend RuntimeException, or a core COUNT query throwing) must
		// degrade THAT type to unknown (-1 / drift null) — not abort the whole report and 500 the caller.
		EmptyPageBootstrapper good = new EmptyPageBootstrapper("obs");
		good.indexableCount = 100;
		EmptyPageBootstrapper boom = new EmptyPageBootstrapper("encounter");
		boom.countIndexableFailure = new IllegalStateException("core COUNT query blew up");
		service.setBootstrappers(Arrays.asList(good, boom));

		Map<String, Long> indexed = new HashMap<>();
		indexed.put("obs", 90L);
		final BackendStore backend = new CountingBackendStore(indexed, Collections.singleton("encounter"));
		service.setBackendSelector(new BackendStoreSelector(Collections.<String, BackendStore> emptyMap()) {
			@Override
			public BackendStore getStore() {
				return backend;
			}
		});

		Map<String, DriftReport.TypeDrift> byType = new HashMap<>();
		for (DriftReport.TypeDrift t : service.getDrift().getTypes()) {
			byType.put(t.getResourceType(), t);
		}
		assertEquals("the report is returned in full despite a sibling type failing", 2, byType.size());

		assertEquals("the healthy type is reported normally", 100, byType.get("obs").getCoreCount());
		assertEquals(90, byType.get("obs").getIndexedCount());
		assertEquals(Long.valueOf(10), byType.get("obs").getDrift());

		// Both counts threw for the bad type -> both unknown -> drift null. The report still came back.
		assertEquals("a thrown core count degrades to unknown", -1, byType.get("encounter").getCoreCount());
		assertEquals("a thrown backend count degrades to unknown", -1, byType.get("encounter").getIndexedCount());
		assertNull(byType.get("encounter").getDrift());
	}

	@Test
	public void getDrift_resolvesCoreCountFromAProviderSuppliedBootstrapper() {
		// getDrift must count provider-supplied types too, not just core ones — the provider-resolution
		// arm (bootstrappers map miss -> provider.getBootstrapper) is a distinct branch. Pins that a
		// provider type's coreCount comes from ITS bootstrapper, keyed by the provider's resource type.
		EmptyPageBootstrapper providerBs = new EmptyPageBootstrapper("appointments_appointment");
		providerBs.indexableCount = 12;
		service.setBootstrappers(Collections.<TypeBootstrapper<?>> emptyList());
		service.setProvidersOverride(Collections.<ResourceTypeProvider> singletonList(
		        new TestProvider("appointments_appointment", providerBs)));

		final BackendStore backend = new CountingBackendStore(
		        Collections.singletonMap("appointments_appointment", 9L));
		service.setBackendSelector(new BackendStoreSelector(Collections.<String, BackendStore> emptyMap()) {
			@Override
			public BackendStore getStore() {
				return backend;
			}
		});

		List<DriftReport.TypeDrift> types = service.getDrift().getTypes();
		assertEquals(1, types.size());
		DriftReport.TypeDrift t = types.get(0);
		assertEquals("appointments_appointment", t.getResourceType());
		assertEquals("core count comes from the provider's bootstrapper", 12, t.getCoreCount());
		assertEquals(9, t.getIndexedCount());
		assertEquals(Long.valueOf(3), t.getDrift());
	}

	@Test
	public void getDrift_reportsIndexedCountUnknownWhenNoBackendWired() {
		// No backend selector installed (the default in this suite): every indexedCount must degrade to
		// -1 ("unknown") and drift to null, rather than NPE on a null store.
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		obs.indexableCount = 100;
		service.setBootstrappers(Collections.singletonList(obs));

		List<DriftReport.TypeDrift> types = service.getDrift().getTypes();
		assertEquals(1, types.size());
		assertEquals(100, types.get(0).getCoreCount());
		assertEquals("no backend -> indexed count unknown", -1, types.get(0).getIndexedCount());
		assertNull(types.get(0).getDrift());
	}

	@Test
	public void bootstrap_concurrentCallsForSameType_serialize() throws InterruptedException {
		// Two callers racing on bootstrap("test") must serialize on a per-type lock. Otherwise both
		// share the same progress row and trample each other's cursor/count writes. Documents are
		// version-protected by Slice A; bookkeeping needs this lock.
		CountDownLatch t1EnteredFetch = new CountDownLatch(1);
		CountDownLatch t1MayProceed = new CountDownLatch(1);
		AtomicInteger fetchCount = new AtomicInteger();

		BlockingBootstrapper b = new BlockingBootstrapper(t1EnteredFetch, t1MayProceed, fetchCount, false);
		service.setBootstrappers(Collections.singletonList(b));

		Thread t1 = new Thread(() -> service.bootstrap("test"));
		t1.start();
		assertTrue("first thread reached fetchPage", t1EnteredFetch.await(2, TimeUnit.SECONDS));

		Thread t2 = new Thread(() -> service.bootstrap("test"));
		t2.start();
		// Briefly: t2 has tried to acquire the lock; verify it's blocked, not running concurrently.
		Thread.sleep(150);
		assertEquals("second thread is blocked on the type lock; only one fetch in flight",
		        1, fetchCount.get());

		t1MayProceed.countDown();
		t1.join(2000);
		t2.join(2000);
		assertEquals("both callers completed; second ran sequentially after first released the lock",
		        2, fetchCount.get());
	}

	@Test
	public void registeredBootstrappersExposedReadOnly() {
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		service.setBootstrappers(Collections.singletonList(obs));
		assertNotNull(service.getBootstrappers().get("obs"));
	}

	@Test
	public void bootstrap_runsProviderBootstrappersAfterCoreTypes() {
		EmptyPageBootstrapper core = new EmptyPageBootstrapper("obs");
		service.setBootstrappers(Collections.singletonList(core));
		EmptyPageBootstrapper providerBs = new EmptyPageBootstrapper("appointments_appointment");
		service.setProvidersOverride(Collections.<ResourceTypeProvider>singletonList(
		        new TestProvider("appointments_appointment", providerBs)));

		service.bootstrap();

		assertEquals(1, core.fetchCount);
		assertEquals("provider's bootstrapper ran", 1, providerBs.fetchCount);
		assertEquals(BootstrapStatus.COMPLETED, dao.find("appointments_appointment").getStatus());
	}

	@Test
	public void bootstrap_typeSpecific_resolvesProviderByName() {
		EmptyPageBootstrapper providerBs = new EmptyPageBootstrapper("billing_bill");
		service.setBootstrappers(Collections.<TypeBootstrapper<?>>emptyList());
		service.setProvidersOverride(Collections.<ResourceTypeProvider>singletonList(
		        new TestProvider("billing_bill", providerBs)));

		service.bootstrap("billing_bill");

		assertEquals(1, providerBs.fetchCount);
		assertEquals(BootstrapStatus.COMPLETED, dao.find("billing_bill").getStatus());
	}

	@Test
	public void bootstrap_skipsProviderWithNullBootstrapper() {
		// A provider with no historical backfill (e.g., type that didn't exist before module install)
		// is metadata-only — the all-types iteration must skip it instead of throwing.
		EmptyPageBootstrapper core = new EmptyPageBootstrapper("obs");
		service.setBootstrappers(Collections.singletonList(core));
		service.setProvidersOverride(Collections.<ResourceTypeProvider>singletonList(
		        new TestProvider("appointments_appointment", null)));

		service.bootstrap();

		assertEquals(1, core.fetchCount);
		// no progress row created for the no-backfill provider — bootstrap never ran for it
		assertEquals(null, dao.find("appointments_appointment"));
	}

	@Test
	public void bootstrap_typeSpecific_providerWithNullBootstrapper_throws() {
		// Asking explicitly to bootstrap a provider that declared no bootstrapper should surface
		// the no-op with a message distinct from "no such type" so the admin sees that the provider
		// exists but has nothing to backfill.
		service.setBootstrappers(Collections.<TypeBootstrapper<?>>emptyList());
		service.setProvidersOverride(Collections.<ResourceTypeProvider>singletonList(
		        new TestProvider("appointments_appointment", null)));

		try {
			service.bootstrap("appointments_appointment");
			fail("expected IllegalArgumentException");
		}
		catch (IllegalArgumentException expected) {
			assertTrue("message must name the type", expected.getMessage().contains("appointments_appointment"));
			assertTrue("message must distinguish from 'unknown type'",
			        expected.getMessage().contains("no historical backfill")
			                || expected.getMessage().contains("declared no bootstrapper"));
		}
	}

	@Test
	public void bootstrap_skipsProviderWithInvalidName() {
		EmptyPageBootstrapper bad = new EmptyPageBootstrapper("UnprefixedAndCamel");
		EmptyPageBootstrapper ok = new EmptyPageBootstrapper("appointments_appointment");
		service.setProvidersOverride(Arrays.<ResourceTypeProvider>asList(
		        new TestProvider("UnprefixedAndCamel", bad),
		        new TestProvider("appointments_appointment", ok)));

		service.bootstrap();

		assertEquals("bad-name provider was skipped at discovery", 0, bad.fetchCount);
		assertEquals("no progress row created for dropped provider", null, dao.find("UnprefixedAndCamel"));
		assertEquals("well-formed sibling still ran", 1, ok.fetchCount);
	}

	@Test
	public void bootstrap_runsCoreTypesBeforeProviders() {
		// ADR Decision 13 promises providers run after core types (so a small provider isn't held
		// up by core obs only when the provider corpus is also small — the common case).
		final List<String> order = new java.util.ArrayList<>();
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		obs.onFetch = order::add;
		EmptyPageBootstrapper enc = new EmptyPageBootstrapper("encounter");
		enc.onFetch = order::add;
		EmptyPageBootstrapper provider = new EmptyPageBootstrapper("appointments_appointment");
		provider.onFetch = order::add;
		service.setBootstrappers(Arrays.<TypeBootstrapper<?>>asList(obs, enc));
		service.setProvidersOverride(Collections.<ResourceTypeProvider>singletonList(
		        new TestProvider("appointments_appointment", provider)));

		service.bootstrap();

		assertEquals(Arrays.asList("obs", "encounter", "appointments_appointment"), order);
	}

	@Test
	public void bootstrap_isolatesProviderWhoseAccessorThrows() {
		// A malformed provider bean (e.g., getResourceType returning null or throwing) must not
		// abort discovery for well-formed peers — same per-type isolation as the bootstrap loop.
		ResourceTypeProvider broken = new ResourceTypeProvider() {
			@Override public String getResourceType() { throw new IllegalStateException("misconfigured"); }
			@Override public ClinicalRecordSerializer<?> getSerializer() { return null; }
			@Override public TypeBootstrapper<?> getBootstrapper() { return null; }
		};
		EmptyPageBootstrapper ok = new EmptyPageBootstrapper("appointments_appointment");
		service.setProvidersOverride(Arrays.asList(
		        broken, new TestProvider("appointments_appointment", ok)));

		service.bootstrap();

		assertEquals("well-formed sibling still ran", 1, ok.fetchCount);
	}

	@Test
	public void bootstrap_skipsProviderWithCoreReservedName() {
		// A provider claiming a core type name (e.g., 'obs') would corrupt routing if accepted.
		// Discovery drops it; the unrelated sibling still runs.
		EmptyPageBootstrapper colliding = new EmptyPageBootstrapper("obs");
		EmptyPageBootstrapper ok = new EmptyPageBootstrapper("appointments_appointment");
		service.setProvidersOverride(Arrays.<ResourceTypeProvider>asList(
		        new TestProvider("obs", colliding),
		        new TestProvider("appointments_appointment", ok)));

		service.bootstrap();

		assertEquals("core-reserved-name provider was skipped at discovery", 0, colliding.fetchCount);
		assertEquals("no progress row created for dropped provider", null, dao.find("obs"));
		assertEquals("well-formed sibling still ran", 1, ok.fetchCount);
	}

	@Test
	public void bootstrap_dropsDuplicateProviderForSameType() {
		// Two providers claiming the same resource type would silently overwrite each other in the
		// dispatch map. Discovery drops the duplicate (keeping the first); the first still runs.
		EmptyPageBootstrapper first = new EmptyPageBootstrapper("appointments_appointment");
		EmptyPageBootstrapper duplicate = new EmptyPageBootstrapper("appointments_appointment");
		service.setProvidersOverride(Arrays.<ResourceTypeProvider>asList(
		        new TestProvider("appointments_appointment", first),
		        new TestProvider("appointments_appointment", duplicate)));

		service.bootstrap();

		assertEquals("first provider ran", 1, first.fetchCount);
		assertEquals("duplicate provider was dropped", 0, duplicate.fetchCount);
	}

	@Test
	public void bootstrap_skipsProviderWithSerializerNameDrift() {
		// Provider claims one resource type but its serializer reports another — bootstrap path and
		// sync path would route to different stores. Discovery rejects it.
		ClinicalRecordSerializer<Object> driftedSerializer = new ClinicalRecordSerializer<Object>() {
			@Override public String getResourceType() { return "appointments_appointment"; }
			@Override public Class<Object> getSupportedType() { return Object.class; }
			@Override public org.openmrs.module.querystore.model.QueryDocument serialize(Object r) { return null; }
		};
		EmptyPageBootstrapper bad = new EmptyPageBootstrapper("billing_bill");
		service.setProvidersOverride(Collections.<ResourceTypeProvider>singletonList(
		        new ResourceTypeProvider() {
			        @Override public String getResourceType() { return "billing_bill"; }
			        @Override public ClinicalRecordSerializer<?> getSerializer() { return driftedSerializer; }
			        @Override public TypeBootstrapper<?> getBootstrapper() { return bad; }
		        }));

		service.bootstrap();

		assertEquals("drifted-name provider was skipped at discovery", 0, bad.fetchCount);
		assertEquals("no progress row created for dropped provider", null, dao.find("billing_bill"));
	}

	@Test
	public void bootstrapSkipsARecordStoredAtItsVersionAndResyncReprojectsIt() {
		AtomicInteger writes = new AtomicInteger();
		service.setQueryStoreService(new NullQueryStoreService() {
			@Override
			public org.openmrs.module.querystore.backend.WriteResult index(QueryDocument document) {
				writes.incrementAndGet();
				return org.openmrs.module.querystore.backend.WriteResult.success();
			}

			@Override
			public Map<String, Instant> findStoredVersions(String resourceType, List<String> resourceUuids) {
				return Collections.singletonMap("obs-1", OneStoredRecordBootstrapper.VERSION);
			}
		});
		service.setBootstrappers(Collections.<TypeBootstrapper<?>> singletonList(new OneStoredRecordBootstrapper()));
		BootstrapProgress completed = new BootstrapProgress("obs");
		completed.setBackend("test-backend");
		completed.setStatus(BootstrapStatus.COMPLETED);
		dao.save(completed);

		service.bootstrap("obs");
		assertEquals("a top-up leaves a record stored at its version alone", 0, writes.get());

		service.resyncType("obs");
		assertEquals("a resync re-projects it", 1, writes.get());
	}

	@Test
	public void anInterruptedResyncResumedByABootstrapKeepsRewriting() {
		// Nothing but the row records that a resync was under way when it stopped: the next bootstrap()
		// resumes it from the cursor, and must not skip the records the resync had left to rewrite.
		AtomicInteger writes = new AtomicInteger();
		service.setQueryStoreService(new NullQueryStoreService() {
			@Override
			public org.openmrs.module.querystore.backend.WriteResult index(QueryDocument document) {
				writes.incrementAndGet();
				return org.openmrs.module.querystore.backend.WriteResult.success();
			}

			@Override
			public Map<String, Instant> findStoredVersions(String resourceType, List<String> resourceUuids) {
				return Collections.singletonMap("obs-1", OneStoredRecordBootstrapper.VERSION);
			}
		});
		service.setBootstrappers(Collections.<TypeBootstrapper<?>> singletonList(new OneStoredRecordBootstrapper()));
		BootstrapProgress interrupted = new BootstrapProgress("obs");
		interrupted.setBackend("test-backend");
		interrupted.setStatus(BootstrapStatus.FAILED);
		dao.save(interrupted);

		service.bootstrap("obs");

		assertEquals("the resumed walk rewrites the record stored at its version", 1, writes.get());
		assertEquals(BootstrapStatus.COMPLETED, dao.find("obs").getStatus());
	}

	@Test
	public void aBackendChangeWalksTheCorpusAfreshWithoutSkipping() {
		// A flip back to a backend that still holds a previous session's documents must not skip
		// them: serializers may have changed since, and the reset exists to walk the corpus afresh.
		AtomicInteger writes = new AtomicInteger();
		service.setQueryStoreService(new NullQueryStoreService() {
			@Override
			public org.openmrs.module.querystore.backend.WriteResult index(QueryDocument document) {
				writes.incrementAndGet();
				return org.openmrs.module.querystore.backend.WriteResult.success();
			}

			@Override
			public Map<String, Instant> findStoredVersions(String resourceType, List<String> resourceUuids) {
				return Collections.singletonMap("obs-1", OneStoredRecordBootstrapper.VERSION);
			}
		});
		service.setBootstrappers(Collections.<TypeBootstrapper<?>> singletonList(new OneStoredRecordBootstrapper()));
		BootstrapProgress previous = new BootstrapProgress("obs");
		previous.setBackend("previous-backend");
		previous.setStatus(BootstrapStatus.COMPLETED);
		dao.save(previous);

		service.bootstrap("obs");

		assertEquals("the reset re-projects the record the store holds", 1, writes.get());
	}

	@Test
	public void ensureIndexed_iteratesEveryRegisteredType() {
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		EmptyPageBootstrapper enc = new EmptyPageBootstrapper("encounter");
		service.setBootstrappers(Arrays.asList(obs, enc));

		service.ensureIndexed("patient-uuid");

		assertEquals(1, obs.fetchForPatientCount);
		assertEquals("patient-uuid", obs.lastPatientUuid);
		assertEquals(1, enc.fetchForPatientCount);
		assertEquals("patient-uuid", enc.lastPatientUuid);
		assertEquals("global cursor untouched — per-patient path persists no progress",
		        null, dao.find("obs"));
	}

	@Test
	public void ensureIndexed_perTypeFailureIsolated() {
		EmptyPageBootstrapper failing = new EmptyPageBootstrapper("obs");
		failing.perPatientFailure = new RuntimeException("boom");
		EmptyPageBootstrapper ok = new EmptyPageBootstrapper("encounter");
		service.setBootstrappers(Arrays.asList(failing, ok));

		assertColdTouchFails("patient-uuid");

		assertEquals(1, failing.fetchForPatientCount);
		assertEquals("non-failing type still ran before the failure was reported",
		        1, ok.fetchForPatientCount);
	}

	@Test
	public void ensureIndexed_aRecordTheEmbedderCannotEmbedFailsTheTouch() {
		// The embedder is down and the patient was never indexed: every record is skipped and
		// nothing is written, so the touch must not read as a projection that succeeded.
		service.setEmbeddingProvider(new EmbeddingProvider() {
			@Override public int getDimensions() { return 8; }
			@Override public float[] embed(String text) { throw new IllegalStateException("embedder unavailable"); }
		});
		service.setBootstrappers(Collections.<TypeBootstrapper<?>> singletonList(new OneRecordBootstrapper(false)));

		assertColdTouchFails("patient-uuid");
	}

	@Test
	public void ensureIndexed_aWriteTheBackendRejectsFailsTheTouch() {
		service.setQueryStoreService(new NullQueryStoreService() {
			@Override
			public org.openmrs.module.querystore.backend.WriteResult index(QueryDocument document) {
				return org.openmrs.module.querystore.backend.WriteResult.failed(
				        new org.openmrs.module.querystore.backend.DocFailure(document.getResourceType(),
				                document.getResourceUuid(), "simulated backend failure", true));
			}
		});
		service.setBootstrappers(Collections.<TypeBootstrapper<?>> singletonList(new OneRecordBootstrapper(false)));

		assertColdTouchFails("patient-uuid");
	}

	@Test
	public void ensureIndexed_aRecordWithNothingToIndexIsNotAFailure() {
		// A null serialization (a group-obs parent) is a skip by design, not a failed projection.
		service.setBootstrappers(Collections.<TypeBootstrapper<?>> singletonList(new OneRecordBootstrapper(true)));

		service.ensureIndexed("patient-uuid");
	}

	@Test
	public void ensureIndexed_withEveryTypeProjected_throwsNothing() {
		service.setBootstrappers(Arrays.asList(new EmptyPageBootstrapper("obs"), new EmptyPageBootstrapper("encounter")));

		service.ensureIndexed("patient-uuid");
	}

	@Test
	public void patientLocks_areBounded_andStableForAUuid() {
		java.util.Set<Object> locks = java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>());
		for (int i = 0; i < 10_000; i++) {
			locks.add(service.patientLock("uuid-" + i));
		}
		assertTrue("10,000 uuids share at most the fixed stripes", locks.size() <= BootstrapServiceImpl.PATIENT_LOCK_STRIPES);
		assertTrue(service.patientLock("uuid-7") == service.patientLock("uuid-7"));
	}

	private void assertColdTouchFails(String patientUuid) {
		try {
			service.ensureIndexed(patientUuid);
			fail("a cold touch that failed to project records must report it");
		}
		catch (IllegalStateException expected) {
			assertTrue(expected.getMessage(), expected.getMessage().contains(patientUuid));
		}
	}

	@Test
	public void ensureIndexed_aPatientWhoseTouchLeftRecordsOutIsProjectedAgain() {
		// One type projects and another fails: the patient now has documents, so the existence
		// probe alone would read the chart as complete from then on. The incomplete touch must keep
		// the patient cold, so a later call (a second read, or a waiter on the per-patient lock)
		// projects it again and reports the gap again instead of returning as if indexed.
		EmptyPageBootstrapper failing = new EmptyPageBootstrapper("condition");
		failing.perPatientFailure = new RuntimeException("serializer bug");
		EmptyPageBootstrapper ok = new EmptyPageBootstrapper("obs");
		service.setBootstrappers(Arrays.<TypeBootstrapper<?>> asList(failing, ok));
		CountingBackendStore backend = installBackend();
		backend.hasDocuments = false;

		assertColdTouchFails("patient-uuid");
		assertTrue(service.isPatientProjectionIncomplete("patient-uuid"));
		backend.hasDocuments = true; // the obs the touch did project

		assertColdTouchFails("patient-uuid");
		assertEquals("the incomplete patient was projected again", 2, failing.fetchForPatientCount);

		failing.perPatientFailure = null;
		service.ensureIndexed("patient-uuid");
		assertEquals(3, failing.fetchForPatientCount);
		assertTrue("a complete projection clears the mark",
		        !service.isPatientProjectionIncomplete("patient-uuid"));

		service.ensureIndexed("patient-uuid");
		assertEquals("a complete patient with documents is not projected again", 3, failing.fetchForPatientCount);
	}

	private CountingBackendStore installBackend() {
		final CountingBackendStore backend = new CountingBackendStore(Collections.<String, Long> emptyMap());
		service.setBackendSelector(new BackendStoreSelector(Collections.<String, BackendStore> emptyMap()) {
			@Override
			public BackendStore getStore() {
				return backend;
			}
		});
		return backend;
	}

	@Test
	public void ensureIndexed_skipsBootstrapperWithoutPerPatientImpl() {
		// A bootstrapper that doesn't override fetchPageForPatient throws UnsupportedOperationException
		// — the per-patient loop must treat it as a per-type skip (logged), not abort the whole call.
		TypeBootstrapper<Object> noPerPatient = new TypeBootstrapper<Object>() {
			@Override public String getResourceType() { return "no_per_patient"; }
			@Override protected ClinicalRecordSerializer<Object> getSerializer() { return null; }
			@Override protected List<Object> fetchPage(Instant a, String u, int p) {
				return Collections.emptyList();
			}
		};
		EmptyPageBootstrapper ok = new EmptyPageBootstrapper("encounter");
		service.setBootstrappers(Arrays.<TypeBootstrapper<?>>asList(noPerPatient, ok));

		service.ensureIndexed("patient-uuid");

		assertEquals("well-formed sibling still ran", 1, ok.fetchForPatientCount);
	}

	@Test
	public void ensureIndexed_nullPatientUuid_isNoOp() {
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		service.setBootstrappers(Collections.singletonList(obs));

		service.ensureIndexed(null);
		service.ensureIndexed("");

		assertEquals("null/empty patient uuid is a no-op", 0, obs.fetchForPatientCount);
	}

	@Test
	public void ensureIndexed_includesProviderBootstrappers() {
		EmptyPageBootstrapper core = new EmptyPageBootstrapper("obs");
		EmptyPageBootstrapper providerBs = new EmptyPageBootstrapper("appointments_appointment");
		service.setBootstrappers(Collections.singletonList(core));
		service.setProvidersOverride(Collections.<ResourceTypeProvider>singletonList(
		        new TestProvider("appointments_appointment", providerBs)));

		service.ensureIndexed("patient-uuid");

		assertEquals(1, core.fetchForPatientCount);
		assertEquals("provider's bootstrapper got the per-patient call too",
		        1, providerBs.fetchForPatientCount);
	}

	@Test
	public void ensureIndexed_concurrentCallsForSamePatient_serialize() throws InterruptedException {
		// Mirrors bootstrap_concurrentCallsForSameType_serialize. The cross-JVM race is absorbed by
		// the Decision 3 version invariant; this lock just prevents redundant projection work in one JVM.
		CountDownLatch t1EnteredFetch = new CountDownLatch(1);
		CountDownLatch t1MayProceed = new CountDownLatch(1);
		AtomicInteger fetchCount = new AtomicInteger();

		BlockingBootstrapper b = new BlockingBootstrapper(t1EnteredFetch, t1MayProceed, fetchCount, true);
		service.setBootstrappers(Collections.singletonList(b));

		Thread t1 = new Thread(() -> service.ensureIndexed("patient-uuid"));
		t1.start();
		assertTrue("first thread reached fetchPageForPatient", t1EnteredFetch.await(2, TimeUnit.SECONDS));

		Thread t2 = new Thread(() -> service.ensureIndexed("patient-uuid"));
		t2.start();
		Thread.sleep(150);
		assertEquals("second thread is blocked on the per-patient lock; only one fetch in flight",
		        1, fetchCount.get());

		t1MayProceed.countDown();
		t1.join(2000);
		t2.join(2000);
		assertEquals("both callers completed; second ran sequentially after first released the lock",
		        2, fetchCount.get());
	}

	@Test
	public void ensureIndexed_concurrentCallsForDifferentPatients_runInParallel() throws InterruptedException {
		// Different patient UUIDs hit different lock entries, so the calls do not serialize.
		CountDownLatch bothEnteredFetch = new CountDownLatch(2);
		CountDownLatch mayProceed = new CountDownLatch(1);

		EmptyPageBootstrapper b = new EmptyPageBootstrapper("obs") {
			@Override
			protected List<Object> fetchPageForPatient(String patientUuid, Instant a, String u, int p) {
				bothEnteredFetch.countDown();
				try {
					if (!mayProceed.await(2, TimeUnit.SECONDS)) {
						fail("test setup deadlock: mayProceed never released");
					}
				}
				catch (InterruptedException ie) {
					Thread.currentThread().interrupt();
				}
				return Collections.emptyList();
			}
		};
		service.setBootstrappers(Collections.singletonList(b));

		Thread t1 = new Thread(() -> service.ensureIndexed("patient-A"));
		Thread t2 = new Thread(() -> service.ensureIndexed("patient-B"));
		t1.start();
		t2.start();

		assertTrue("both threads entered fetchPageForPatient concurrently (different patient locks)",
		        bothEnteredFetch.await(2, TimeUnit.SECONDS));

		mayProceed.countDown();
		t1.join(2000);
		t2.join(2000);
	}

	@Test
	public void projectionProgress_countsTypesDone_whileAPatientProjects_andIsGoneAfter() {
		List<String> seen = new java.util.ArrayList<String>();
		java.util.function.Consumer<String> record = t -> {
			org.openmrs.module.querystore.api.ProjectionProgress p = service.getProjectionProgress("patient-uuid");
			seen.add(p.getDone() + "/" + p.getTotal());
			assertNull("another patient is not projecting", service.getProjectionProgress("patient-other"));
		};
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		obs.onFetch = record;
		EmptyPageBootstrapper enc = new EmptyPageBootstrapper("encounter");
		enc.onFetch = record;
		enc.perPatientFailure = new IllegalStateException("encounters failed");
		EmptyPageBootstrapper cond = new EmptyPageBootstrapper("condition");
		cond.onFetch = record;
		service.setBootstrappers(Arrays.asList(obs, enc, cond));

		assertNull(service.getProjectionProgress("patient-uuid"));
		try {
			service.reindexPatient("patient-uuid");
			fail("expected the encounter failure to be reported");
		}
		catch (IncompleteProjectionException expected) {
			// a failed type still counts as done: the projection moved past it
		}

		assertEquals(Arrays.asList("0/3", "1/3", "2/3"), seen);
		assertNull("no progress once the projection has finished", service.getProjectionProgress("patient-uuid"));
	}

	@Test
	public void forgetPatient_checksThatThePatientIsStillDroppable_underItsPatientLock_beforeDeletingAnything() {
		// code r3 S2: a retry can rebuild the chart while the drop waits for the lock; the check that
		// the patient is still failed and not warming must run once the lock is held.
		final int[] deletes = { 0 };
		service.setQueryStoreService(new RecordingQueryStoreService(new java.util.ArrayList<String>()) {

			@Override
			public org.openmrs.module.querystore.backend.BulkWriteResult bulkDeleteByPatient(String patientUuid) {
				deletes[0]++;
				return super.bulkDeleteByPatient(patientUuid);
			}
		});
		final boolean[] checkedUnderLock = { false };

		boolean gone = service.forgetPatient("patient-uuid", () -> {
			checkedUnderLock[0] = Thread.holdsLock(service.patientLock("patient-uuid"));
			return false;
		});

		assertFalse(gone);
		assertEquals("nothing deleted", 0, deletes[0]);
		assertTrue(checkedUnderLock[0]);
	}

	@Test
	public void forgetPatient_deletesThePatientsDocuments_underItsPatientLock_andSaysWhetherTheChartIsGone() {
		final boolean[] locked = { false };
		final org.openmrs.module.querystore.backend.BulkWriteResult[] result = {
		        new org.openmrs.module.querystore.backend.BulkWriteResult(2, 2, Collections.emptyList()) };
		service.setQueryStoreService(new RecordingQueryStoreService(new java.util.ArrayList<String>()) {

			@Override
			public org.openmrs.module.querystore.backend.BulkWriteResult bulkDeleteByPatient(String patientUuid) {
				locked[0] = Thread.holdsLock(service.patientLock(patientUuid));
				return result[0];
			}
		});
		BackendStore store = org.mockito.Mockito.mock(BackendStore.class);
		service.setBackendSelector(new BackendStoreSelector(Collections.<String, BackendStore> emptyMap()) {
			@Override
			public BackendStore getStore() {
				return store;
			}
		});

		assertTrue("every type deleted and nothing left", service.forgetPatient("patient-uuid", () -> true));
		assertTrue("so it cannot interleave with a projection of the patient", locked[0]);

		org.mockito.Mockito.when(store.existsByPatient("patient-uuid")).thenReturn(true);
		assertFalse("a document is still there", service.forgetPatient("patient-uuid", () -> true));

		org.mockito.Mockito.when(store.existsByPatient("patient-uuid")).thenReturn(false);
		result[0] = new org.openmrs.module.querystore.backend.BulkWriteResult(2, 1, Collections.singletonList(
		    new org.openmrs.module.querystore.backend.DocFailure("obs", "patient-uuid", "IOException", true)));
		assertFalse("a type's delete failed", service.forgetPatient("patient-uuid", () -> true));

		result[0] = null;
		assertFalse("no result is no proof", service.forgetPatient("patient-uuid", () -> true));
		assertFalse(service.forgetPatient(null, () -> true));
	}

	@Test
	public void reindexPatient_whoseDeleteReportsAFailure_throws_beforeItsAfterDeleteHookOrAnyProjection() {
		// code r3 S1: an index whose delete failed still holds the old rows, so the chart is not gone.
		List<String> events = new java.util.ArrayList<String>();
		final org.openmrs.module.querystore.backend.BulkWriteResult[] result = {
		        new org.openmrs.module.querystore.backend.BulkWriteResult(3, 0, Collections.singletonList(
		            new org.openmrs.module.querystore.backend.DocFailure("obs", "patient-uuid", "IOException", true))) };
		service.setQueryStoreService(new RecordingQueryStoreService(events) {

			@Override
			public org.openmrs.module.querystore.backend.BulkWriteResult bulkDeleteByPatient(String patientUuid) {
				events.add("delete");
				return result[0];
			}
		});
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		obs.onFetch = t -> events.add("project:" + t);
		service.setBootstrappers(Collections.singletonList(obs));

		for (int attempt = 0; attempt < 2; attempt++) {
			try {
				service.reindexPatient("patient-uuid", () -> events.add("after-delete"));
				fail("a delete that did not finish must fail the reindex");
			}
			catch (IllegalStateException expected) {
				// pass
			}
			result[0] = null;
		}

		assertEquals("no hook, no projection, for a failed result or no result", Arrays.asList("delete", "delete"), events);
	}

	@Test
	public void projectionProgress_namesTheTypesFinishedWithEveryRecordWritten_notOneThatFailedOrLeftARecordOut() {
		// A projecting chart is searched over these types alone: a type part way through, or one that
		// left a record out, would answer with an older value as its newest. A type with no per-patient
		// projection has nothing on its way, so it counts as finished.
		List<String> seen = new java.util.ArrayList<String>();
		java.util.function.Consumer<String> record = t -> seen.add(t + " sees "
		        + service.getProjectionProgress("patient-uuid").getFinishedTypes());
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		obs.onFetch = record;
		EmptyPageBootstrapper enc = new EmptyPageBootstrapper("encounter");
		enc.onFetch = record;
		enc.perPatientFailure = new IllegalStateException("encounters failed");
		TypeBootstrapper<String> cond = new TypeBootstrapper<String>() {

			@Override public String getResourceType() { return "condition"; }
			@Override protected Instant getDateChanged(String e) { return Instant.EPOCH; }
			@Override protected String getUuid(String e) { return e; }
			@Override protected List<String> fetchPage(Instant a, String u, int p) { return Collections.emptyList(); }

			@Override
			protected List<String> fetchPageForPatient(String patientUuid, Instant after, String afterUuid, int pageSize) {
				if (afterUuid != null) {
					return Collections.emptyList();
				}
				record.accept("condition");
				return Collections.singletonList("cond-1");
			}

			@Override
			protected ClinicalRecordSerializer<String> getSerializer() {
				return new ClinicalRecordSerializer<String>() {
					@Override public String getResourceType() { return "condition"; }
					@Override public Class<String> getSupportedType() { return String.class; }
					@Override public QueryDocument serialize(String uuid) {
						throw new IllegalStateException("cannot serialize " + uuid);
					}
				};
			}
		};
		EmptyPageBootstrapper allergy = new EmptyPageBootstrapper("allergy");
		allergy.onFetch = record;
		EmptyPageBootstrapper reference = new EmptyPageBootstrapper("reference");
		reference.perPatientFailure = new UnsupportedOperationException("no per-patient projection");
		EmptyPageBootstrapper visit = new EmptyPageBootstrapper("visit");
		visit.onFetch = record;
		service.setBootstrappers(Arrays.<TypeBootstrapper<?>> asList(obs, enc, cond, allergy, reference, visit));

		try {
			service.reindexPatient("patient-uuid");
			fail("expected the failed type and the left-out record to be reported");
		}
		catch (IncompleteProjectionException expected) {
			// pass
		}

		assertEquals(Arrays.asList("obs sees []", "encounter sees [obs]", "condition sees [obs]", "allergy sees [obs]",
		    "visit sees [obs, allergy, reference]"), seen);
	}

	@Test
	public void reindexPatient_runsItsAfterDeleteHook_betweenTheDeleteAndTheProjection() {
		List<String> events = new java.util.ArrayList<String>();
		service.setQueryStoreService(new RecordingQueryStoreService(events));
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		obs.onFetch = t -> events.add("project:" + t);
		service.setBootstrappers(Collections.singletonList(obs));

		service.reindexPatient("patient-uuid", () -> events.add("after-delete"));

		assertEquals(Arrays.asList("delete", "after-delete", "project:obs"), events);
	}

	@Test
	public void reindexPatient_deletesExistingDocsThenReprojectsEveryType() {
		List<String> events = new java.util.ArrayList<String>();
		RecordingQueryStoreService qs = new RecordingQueryStoreService(events);
		service.setQueryStoreService(qs);
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		obs.onFetch = t -> events.add("project:" + t);
		EmptyPageBootstrapper enc = new EmptyPageBootstrapper("encounter");
		enc.onFetch = t -> events.add("project:" + t);
		service.setBootstrappers(Arrays.asList(obs, enc));

		service.reindexPatient("patient-uuid");

		assertEquals("patient's existing docs must be deleted exactly once", 1, qs.bulkDeleteCount);
		assertEquals("patient-uuid", qs.lastDeletedPatient);
		assertEquals("every registered type must be re-projected", 1, obs.fetchForPatientCount);
		assertEquals(1, enc.fetchForPatientCount);
		assertEquals("patient-uuid", obs.lastPatientUuid);
		// Order invariant — load-bearing: delete MUST precede projection. Projecting first and then
		// deleting would re-add the patient's records and then wipe them, leaving the patient EMPTY
		// (silent data loss). Pin delete as the first recorded event.
		assertEquals("delete must happen before any projection", "delete", events.get(0));
		assertTrue("both types projected after the delete",
		        events.contains("project:obs") && events.contains("project:encounter"));
	}

	@Test
	public void reindexPatient_nullOrBlankUuid_isNoOp() {
		List<String> events = new java.util.ArrayList<String>();
		RecordingQueryStoreService qs = new RecordingQueryStoreService(events);
		service.setQueryStoreService(qs);
		EmptyPageBootstrapper obs = new EmptyPageBootstrapper("obs");
		obs.onFetch = t -> events.add("project:" + t);
		service.setBootstrappers(Arrays.asList(obs));

		service.reindexPatient(null);
		service.reindexPatient("");

		assertEquals("null/blank uuid must not delete anything", 0, qs.bulkDeleteCount);
		assertEquals("null/blank uuid must not project anything", 0, obs.fetchForPatientCount);
	}

	@Test
	public void reindexPatient_perTypeFailureIsolated() {
		RecordingQueryStoreService qs = new RecordingQueryStoreService(new java.util.ArrayList<String>());
		service.setQueryStoreService(qs);
		EmptyPageBootstrapper failing = new EmptyPageBootstrapper("obs");
		failing.perPatientFailure = new RuntimeException("boom");
		EmptyPageBootstrapper ok = new EmptyPageBootstrapper("encounter");
		service.setBootstrappers(Arrays.asList(failing, ok));

		try {
			service.reindexPatient("patient-uuid");
			fail("a re-projection that left records out must report it");
		}
		catch (IllegalStateException expected) {
			assertTrue(expected.getMessage(), expected.getMessage().contains("patient-uuid"));
		}

		assertEquals(1, qs.bulkDeleteCount);
		assertEquals("a per-type projection failure must not abort the rest", 1, ok.fetchForPatientCount);
		assertTrue("the patient stays marked incomplete for its reads",
		        service.isPatientProjectionIncomplete("patient-uuid"));

		failing.perPatientFailure = null;
		service.reindexPatient("patient-uuid");
		assertTrue("a complete re-projection clears the mark",
		        !service.isPatientProjectionIncomplete("patient-uuid"));
	}

	// ---------- fakes ----------

	/** QueryStoreService that records bulkDeleteByPatient calls (and order, via the shared events
	 *  list) so reindex tests can pin the delete-before-projection invariant. */
	private static class RecordingQueryStoreService implements QueryStoreService {

		private final List<String> events;

		int bulkDeleteCount;

		String lastDeletedPatient;

		RecordingQueryStoreService(List<String> events) {
			this.events = events;
		}

		@Override
		public org.openmrs.module.querystore.backend.BulkWriteResult bulkDeleteByPatient(String patientUuid) {
			bulkDeleteCount++;
			lastDeletedPatient = patientUuid;
			events.add("delete");
			return new org.openmrs.module.querystore.backend.BulkWriteResult(0, 0, java.util.Collections.<org.openmrs.module.querystore.backend.DocFailure> emptyList());
		}

		@Override
		public org.openmrs.module.querystore.backend.WriteResult index(QueryDocument document) {
			return org.openmrs.module.querystore.backend.WriteResult.success();
		}

		@Override public void delete(String resourceType, String resourceUuid) { }

		@Override public List<QueryDocument> searchByPatient(String p, String q, int l) { return Collections.emptyList(); }

		@Override public List<QueryDocument> search(String q, int l) { return Collections.emptyList(); }

		@Override public List<QueryDocument> getPatientChart(String patientUuid) { return Collections.emptyList(); }

		@Override public void onStartup() { }

		@Override public void onShutdown() { }
	}

	/**
	 * Bootstrapper whose corpus is empty — fetchPage is called once, returns no records, the loop
	 * exits and the bootstrapper completes. Tracks the (cursor, uuid) it was invoked with so tests
	 * can pin the resume-from-progress semantics, and a failure can be injected to exercise the
	 * service's continue-on-error behavior.
	 */
	/** Minimal backend that only knows how to count by type; every other operation is out of scope. */
	private static final class CountingBackendStore implements BackendStore {

		private final Map<String, Long> counts;

		private final Set<String> failing;

		/** What {@link #existsByPatient} answers for every patient; {@code null} leaves it out of scope. */
		Boolean hasDocuments;

		CountingBackendStore(Map<String, Long> counts) {
			this(counts, Collections.<String> emptySet());
		}

		CountingBackendStore(Map<String, Long> counts, Set<String> failing) {
			this.counts = counts;
			this.failing = failing;
		}

		@Override
		public long countByType(String resourceType) {
			if (failing.contains(resourceType)) {
				throw new IllegalStateException("backend count failed for " + resourceType);
			}
			return counts.containsKey(resourceType) ? counts.get(resourceType) : -1L;
		}

		@Override
		public void ensureSchema(String resourceType, org.openmrs.module.querystore.backend.SchemaSpec spec) {
			throw new UnsupportedOperationException();
		}

		@Override
		public void deleteSchema(String resourceType) {
			throw new UnsupportedOperationException();
		}

		@Override
		public org.openmrs.module.querystore.backend.WriteResult upsert(QueryDocument doc) {
			throw new UnsupportedOperationException();
		}

		@Override
		public org.openmrs.module.querystore.backend.WriteResult delete(String resourceType, String uuid) {
			throw new UnsupportedOperationException();
		}

		@Override
		public org.openmrs.module.querystore.backend.BulkWriteResult bulkUpsert(List<QueryDocument> docs) {
			throw new UnsupportedOperationException();
		}

		@Override
		public org.openmrs.module.querystore.backend.BulkWriteResult bulkDelete(String resourceType, List<String> uuids) {
			throw new UnsupportedOperationException();
		}

		@Override
		public org.openmrs.module.querystore.backend.BulkWriteResult bulkDeleteByPatient(String patientUuid) {
			throw new UnsupportedOperationException();
		}

		@Override
		public boolean existsByPatient(String patientUuid) {
			if (hasDocuments == null) {
				throw new UnsupportedOperationException();
			}
			return hasDocuments;
		}

		@Override
		public List<QueryDocument> findAllByPatient(String patientUuid) {
			throw new UnsupportedOperationException();
		}

		@Override
		public org.openmrs.module.querystore.backend.SearchResult bm25(org.openmrs.module.querystore.backend.SearchRequest request) {
			throw new UnsupportedOperationException();
		}

		@Override
		public org.openmrs.module.querystore.backend.SearchResult knn(org.openmrs.module.querystore.backend.SearchRequest request) {
			throw new UnsupportedOperationException();
		}

		@Override
		public org.openmrs.module.querystore.backend.BackendCapabilities capabilities() {
			throw new UnsupportedOperationException();
		}

		@Override
		public org.openmrs.module.querystore.backend.HealthStatus health() {
			throw new UnsupportedOperationException();
		}
	}

	private static class EmptyPageBootstrapper extends TypeBootstrapper<Object> {
		private final String type;
		int fetchCount;
		int fetchForPatientCount;
		String lastPatientUuid;
		Instant lastAfterDateChanged;
		String lastAfterUuid;
		RuntimeException failure;
		RuntimeException perPatientFailure;
		java.util.function.Consumer<String> onFetch;
		long indexableCount = -1;
		RuntimeException countIndexableFailure;

		EmptyPageBootstrapper(String type) { this.type = type; }

		@Override public String getResourceType() { return type; }
		@Override protected ClinicalRecordSerializer<Object> getSerializer() { return null; }
		@Override protected Instant getDateChanged(Object e) { return null; }
		@Override protected String getUuid(Object e) { return null; }
		@Override public long countIndexable() {
			if (countIndexableFailure != null) {
				throw countIndexableFailure;
			}
			return indexableCount;
		}

		@Override
		protected List<Object> fetchPage(Instant afterDateChanged, String afterUuid, int pageSize) {
			fetchCount++;
			lastAfterDateChanged = afterDateChanged;
			lastAfterUuid = afterUuid;
			if (onFetch != null) {
				onFetch.accept(type);
			}
			if (failure != null) {
				throw failure;
			}
			return Collections.emptyList();
		}

		@Override
		protected List<Object> fetchPageForPatient(String patientUuid, Instant afterDateChanged, String afterUuid,
		                                           int pageSize) {
			fetchForPatientCount++;
			lastPatientUuid = patientUuid;
			lastAfterDateChanged = afterDateChanged;
			lastAfterUuid = afterUuid;
			if (onFetch != null) {
				onFetch.accept(type);
			}
			if (perPatientFailure != null) {
				throw perPatientFailure;
			}
			return Collections.emptyList();
		}
	}

	/**
	 * Bootstrapper whose first invocation parks at a latch — lets a test verify that a second
	 * concurrent call waits for a lock rather than running in parallel. {@code blockOnPerPatient}
	 * selects which entry point blocks ({@code fetchPage} vs {@code fetchPageForPatient}); the
	 * other returns an empty page immediately so a single test can exercise just one path.
	 */
	private static final class BlockingBootstrapper extends TypeBootstrapper<Object> {
		private final CountDownLatch entered;
		private final CountDownLatch mayProceed;
		private final AtomicInteger fetchCount;
		private final boolean blockOnPerPatient;
		private boolean firstCall = true;

		BlockingBootstrapper(CountDownLatch entered, CountDownLatch mayProceed, AtomicInteger fetchCount,
		                     boolean blockOnPerPatient) {
			this.entered = entered;
			this.mayProceed = mayProceed;
			this.fetchCount = fetchCount;
			this.blockOnPerPatient = blockOnPerPatient;
		}

		@Override public String getResourceType() { return "test"; }
		@Override protected ClinicalRecordSerializer<Object> getSerializer() { return null; }
		@Override protected Instant getDateChanged(Object e) { return null; }
		@Override protected String getUuid(Object e) { return null; }

		@Override
		protected List<Object> fetchPage(Instant afterDateChanged, String afterUuid, int pageSize) {
			return blockOnPerPatient ? Collections.emptyList() : park();
		}

		@Override
		protected List<Object> fetchPageForPatient(String patientUuid, Instant a, String u, int p) {
			return blockOnPerPatient ? park() : Collections.emptyList();
		}

		private List<Object> park() {
			fetchCount.incrementAndGet();
			if (firstCall) {
				firstCall = false;
				entered.countDown();
				try {
					mayProceed.await();
				}
				catch (InterruptedException ie) {
					Thread.currentThread().interrupt();
				}
			}
			return Collections.emptyList();
		}
	}

	/** Minimal {@link ResourceTypeProvider} pairing a resource type name with a bootstrapper.
	 *  Serializer slot is unused in these tests because the bootstrapper is exercised directly. */
	private static final class TestProvider implements ResourceTypeProvider {
		private final String name;
		private final TypeBootstrapper<?> bootstrapper;

		TestProvider(String name, TypeBootstrapper<?> bootstrapper) {
			this.name = name;
			this.bootstrapper = bootstrapper;
		}

		@Override public String getResourceType() { return name; }
		@Override public ClinicalRecordSerializer<?> getSerializer() { return null; }
		@Override public TypeBootstrapper<?> getBootstrapper() { return bootstrapper; }
	}

	private static class NullQueryStoreService implements QueryStoreService {
		@Override
		public org.openmrs.module.querystore.backend.WriteResult index(QueryDocument document) {
			return org.openmrs.module.querystore.backend.WriteResult.success();
		}
		@Override public void delete(String resourceType, String resourceUuid) { }
		@Override public org.openmrs.module.querystore.backend.BulkWriteResult bulkDeleteByPatient(String patientUuid) { return new org.openmrs.module.querystore.backend.BulkWriteResult(0, 0, java.util.Collections.<org.openmrs.module.querystore.backend.DocFailure> emptyList()); }
		@Override public List<QueryDocument> searchByPatient(String p, String q, int l) { return Collections.emptyList(); }
		@Override public List<QueryDocument> search(String q, int l) { return Collections.emptyList(); }
		@Override public List<QueryDocument> getPatientChart(String patientUuid) { return Collections.emptyList(); }
		@Override public void onStartup() { }
		@Override public void onShutdown() { }
	}

	/** One per-patient record, serialized to a document or, with {@code nothingToIndex}, to null. */
	private static final class OneRecordBootstrapper extends TypeBootstrapper<String> {
		private final boolean nothingToIndex;

		OneRecordBootstrapper(boolean nothingToIndex) { this.nothingToIndex = nothingToIndex; }

		@Override public String getResourceType() { return "obs"; }
		@Override protected Instant getDateChanged(String e) { return Instant.EPOCH; }
		@Override protected String getUuid(String e) { return e; }
		@Override protected List<String> fetchPage(Instant a, String u, int p) { return Collections.emptyList(); }

		@Override
		protected List<String> fetchPageForPatient(String patientUuid, Instant afterDateChanged, String afterUuid,
		                                           int pageSize) {
			return afterUuid == null ? Collections.singletonList("obs-1") : Collections.<String> emptyList();
		}

		@Override
		protected ClinicalRecordSerializer<String> getSerializer() {
			return new ClinicalRecordSerializer<String>() {
				@Override public String getResourceType() { return "obs"; }
				@Override public Class<String> getSupportedType() { return String.class; }
				@Override public QueryDocument serialize(String uuid) {
					if (nothingToIndex) {
						return null;
					}
					QueryDocument doc = new QueryDocument();
					doc.setResourceType("obs");
					doc.setResourceUuid(uuid);
					doc.setPatientUuid("patient-uuid");
					doc.setText("Weight: 70 kg");
					return doc;
				}
			};
		}
	}

	private static final class ZeroEmbedder implements EmbeddingProvider {
		@Override public int getDimensions() { return 8; }
		@Override public float[] embed(String text) { return new float[8]; }
	}

	private static final class InMemoryDao extends BootstrapProgressDao {
		final Map<String, BootstrapProgress> store = new HashMap<>();

		InMemoryDao() { super(null); }

		@Override public BootstrapProgress find(String resourceType) { return store.get(resourceType); }

		@Override
		public List<BootstrapProgress> findAll() {
			return new java.util.ArrayList<>(store.values());
		}

		@Override public void save(BootstrapProgress p) { store.put(p.getResourceType(), p); }
	}

	/** One obs record at a fixed version, on every scan. */
	private static final class OneStoredRecordBootstrapper extends TypeBootstrapper<String> {
		static final Instant VERSION = Instant.parse("2026-01-01T00:00:00Z");

		@Override public String getResourceType() { return "obs"; }
		@Override protected Instant getDateChanged(String e) { return VERSION; }
		@Override protected String getUuid(String e) { return e; }
		@Override protected boolean versionTracksContent() { return true; }

		@Override
		protected List<String> fetchPage(Instant afterDateChanged, String afterUuid, int pageSize) {
			return afterUuid == null ? Collections.singletonList("obs-1") : Collections.<String> emptyList();
		}

		@Override
		protected ClinicalRecordSerializer<String> getSerializer() {
			return new ClinicalRecordSerializer<String>() {
				@Override public String getResourceType() { return "obs"; }
				@Override public Class<String> getSupportedType() { return String.class; }
				@Override public QueryDocument serialize(String uuid) {
					QueryDocument doc = new QueryDocument();
					doc.setResourceType("obs");
					doc.setResourceUuid(uuid);
					doc.setPatientUuid("patient-uuid");
					doc.setText("Weight: 70 kg");
					doc.setLastModified(VERSION);
					return doc;
				}
			};
		}
	}
}
