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
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import java.util.Collections;
import java.util.Date;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;
import org.openmrs.CodedOrFreeText;
import org.openmrs.Condition;
import org.openmrs.Encounter;
import org.openmrs.EncounterType;
import org.openmrs.Obs;
import org.openmrs.Patient;
import org.openmrs.module.querystore.api.impl.QueryStoreServiceImpl;
import org.openmrs.module.querystore.backend.lucene.LuceneBackendStore;
import org.openmrs.module.querystore.embedding.EmbeddingProvider;
import org.openmrs.module.querystore.sync.SyncTestSupport.ImmediateDispatcher;
import org.openmrs.module.querystore.sync.SyncTestSupport.RecordingService;
import org.openmrs.module.querystore.sync.SyncTestSupport.ZeroEmbedder;
import org.openmrs.module.querystore.model.QueryDocument;
import org.openmrs.module.querystore.serialization.ConditionRecordSerializer;
import org.openmrs.module.querystore.serialization.EncounterRecordSerializer;
import org.openmrs.module.querystore.serialization.ObsRecordSerializer;
import org.openmrs.module.querystore.serialization.PatientRecordSerializer;
import org.openmrs.module.querystore.util.DateFormatUtil;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

/**
 * Direct tests of the projection the events consumer drives (ADR Decision 12). Locks its behaviour
 * — per-node voided routing, purge override, the serializer-carried patient sweep — independently of
 * the event-trigger plumbing (which {@code CoreServiceEventListenerTest} covers).
 */
public class RecordProjectorTest {

	@Rule
	public TemporaryFolder tempFolder = new TemporaryFolder();

	private RecordingService service;

	private RecordIndexer indexer;

	private ImmediateDispatcher dispatcher;

	@Before
	public void setUp() {
		service = new RecordingService();
		indexer = new RecordIndexer(service, new ZeroEmbedder());
		dispatcher = new ImmediateDispatcher();
	}

	@Test
	public void project_nonVoided_indexes() {
		RecordProjector.project(new EncounterRecordSerializer(), encounter("enc-1", false), false,
		    indexer, dispatcher);

		assertEquals(1, service.indexed.size());
		assertTrue(service.deleted.isEmpty());
	}

	@Test
	public void project_voided_deletesInsteadOfIndexing() {
		RecordProjector.project(new EncounterRecordSerializer(), encounter("enc-v", true), false,
		    indexer, dispatcher);

		assertTrue("voided entity must not be indexed (ADR Decision 10)", service.indexed.isEmpty());
		assertEquals(1, service.deleted.size());
		assertEquals("enc-v", service.deleted.get(0)[1]);
	}

	@Test
	public void project_purge_deletesEvenWhenNotVoided() {
		RecordProjector.project(new EncounterRecordSerializer(), encounter("enc-p", false), true,
		    indexer, dispatcher);

		assertTrue(service.indexed.isEmpty());
		assertEquals(1, service.deleted.size());
		assertEquals("enc-p", service.deleted.get(0)[1]);
		// Load-bearing: a non-patient purge must NOT sweep the patient's whole chart. Only
		// PatientRecordSerializer overrides the sweep hook; the default returning null is what keeps
		// purging one encounter from silently erasing every document for that patient_uuid.
		assertTrue("non-patient purge must not trigger a patient sweep",
		    service.bulkDeletedPatients.isEmpty());
	}

	@Test
	public void project_purgePatient_sweepsTheWholeChart() {
		Patient patient = new Patient();
		patient.setUuid("pat-1");

		RecordProjector.project(new PatientRecordSerializer(), patient, true, indexer, dispatcher);

		assertEquals("patient row deleted", 1, service.deleted.size());
		assertEquals("cross-type sweep fired for the patient uuid (serializer-carried hook)",
		    1, service.bulkDeletedPatients.size());
		assertEquals("pat-1", service.bulkDeletedPatients.get(0));
	}

	@Test
	public void project_readsTheVersionTheSaveStampsBeforeTheWriteRuns() {
		// The save event publishes before the save stamps dateCreated, so the version is read when
		// the after-commit write runs; without it the document carries no version at all, which
		// disables the backend's version guard and the bootstrap top-up's skip.
		Encounter enc = encounter("enc-new", false);
		java.util.List<Runnable> pending = new java.util.ArrayList<>();
		AfterCommitDispatcher afterCommit = new AfterCommitDispatcher(new SyncExecutor()) {
			@Override
			public void dispatchPrepared(String orderingKey, java.util.function.Supplier<Runnable> prepare) {
				pending.add(() -> prepare.get().run());
			}
		};

		RecordProjector.project(new EncounterRecordSerializer(), enc, false, indexer, afterCommit);
		Date stamped = new Date(1792479801789L);
		enc.setDateCreated(stamped);
		pending.forEach(Runnable::run);

		assertEquals(stamped.toInstant(), service.indexed.get(0).getLastModified());
	}

	@Test
	public void project_indexesWhatTheSaveCommittedNotTheStateTheEventSaw() {
		// The save event publishes before the save stamps dateCreated, and a condition's record_date
		// is its dateCreated. Indexing the event-time serialization would store no record_date, and
		// with the committed version stamped on it the restart top-up would never repair it.
		Condition condition = new Condition();
		condition.setUuid("cond-new");
		CodedOrFreeText name = new CodedOrFreeText();
		name.setNonCoded("Hypertension");
		condition.setCondition(name);
		Patient patient = new Patient();
		patient.setUuid("patient-uuid");
		condition.setPatient(patient);
		java.util.List<Runnable> pending = new java.util.ArrayList<>();

		RecordProjector.project(new ConditionRecordSerializer(), condition, false, indexer, deferred(pending));
		Date stamped = new Date(1792479801789L);
		condition.setDateCreated(stamped);
		pending.forEach(Runnable::run);

		QueryDocument indexed = service.indexed.get(0);
		assertEquals(DateFormatUtil.toLocalDate(stamped), indexed.getDate());
		assertEquals(stamped.toInstant(), indexed.getLastModified());
	}

	@Test
	public void project_leavesTheVersionUnsetWhenTheCommittedRecordCannotBeSerialized() {
		// The event-time content predates the save, so it must not carry the committed version:
		// without one, the restart top-up rewrites the document from core instead of skipping it.
		Encounter enc = encounter("enc-new", false);
		java.util.List<Runnable> pending = new java.util.ArrayList<>();
		EncounterRecordSerializer failsAfterCommit = new EncounterRecordSerializer() {
			private int calls;

			@Override
			protected void populate(Encounter encounter, QueryDocument doc) {
				if (++calls > 1) {
					throw new IllegalStateException("lazy association outside its session");
				}
				super.populate(encounter, doc);
			}
		};

		RecordProjector.project(failsAfterCommit, enc, false, indexer, deferred(pending));
		enc.setDateCreated(new Date(1792479801789L));
		pending.forEach(Runnable::run);

		assertEquals(1, service.indexed.size());
		assertNull(service.indexed.get(0).getLastModified());
	}

	@Test
	public void project_keepsTheEventTimeVersionOfAnEditedRecordItCannotSerializeAgain() {
		// Cleared, the version would make the Elasticsearch write unversioned, which moves the stored
		// version past the previous save's second and refuses the rewrite a resync issues at it.
		Encounter enc = encounter("enc-edited", false);
		Date previousSave = new Date(1792479801000L);
		enc.setDateChanged(previousSave);
		java.util.List<Runnable> pending = new java.util.ArrayList<>();
		EncounterRecordSerializer failsAfterCommit = new EncounterRecordSerializer() {
			private int calls;

			@Override
			protected void populate(Encounter encounter, QueryDocument doc) {
				if (++calls > 1) {
					throw new IllegalStateException("lazy association outside its session");
				}
				super.populate(encounter, doc);
			}
		};

		RecordProjector.project(failsAfterCommit, enc, false, indexer, deferred(pending));
		pending.forEach(Runnable::run);

		assertEquals(1, service.indexed.size());
		assertEquals(previousSave.toInstant(), service.indexed.get(0).getLastModified());
	}

	@Test
	public void project_indexesTheCommittedStateEvenWhenTheEntityChangesBeforeTheWorkerRuns() {
		// The committing thread prepares the document right after commit; the pool worker that embeds
		// and writes may run after a later transaction changed the same instance and rolled back.
		Encounter enc = encounter("enc-committed", false);
		java.util.List<java.util.function.Supplier<Runnable>> afterCommit = new java.util.ArrayList<>();
		AfterCommitDispatcher twoPhase = new AfterCommitDispatcher(new SyncExecutor()) {
			@Override
			public void dispatchPrepared(String orderingKey, java.util.function.Supplier<Runnable> prepare) {
				afterCommit.add(prepare);
			}
		};

		RecordProjector.project(new EncounterRecordSerializer(), enc, false, indexer, twoPhase);
		Date committed = new Date(1792479801000L);
		enc.setDateCreated(committed);
		Runnable worker = afterCommit.get(0).get();
		enc.setDateCreated(new Date(1792566201000L));
		enc.setVoided(true);
		worker.run();

		assertEquals(1, service.indexed.size());
		assertEquals(committed.toInstant(), service.indexed.get(0).getLastModified());
	}

	@Test
	public void project_createThenVoidInQuickSuccession_doesNotResurrectVoidedDocInLucene() throws Exception {
		// Regression test for issue #67: a slow embed+upsert from create must finish before a
		// subsequent void/delete for the same record executes, so the voided document does not
		// survive in the read store.
		SyncExecutor executor = new SyncExecutor(2);
		executor.start();
		try (LuceneBackendStore store = new LuceneBackendStore(tempFolder.newFolder("lucene").toPath())) {
			QueryStoreServiceImpl qs = new QueryStoreServiceImpl();
			qs.setBackend(store);
			CountDownLatch embedEntered = new CountDownLatch(1);
			CountDownLatch releaseEmbed = new CountDownLatch(1);
			RecordIndexer slowIndexer = new RecordIndexer(qs, blockingEmbedder(embedEntered, releaseEmbed));
			AfterCommitDispatcher realDispatcher = new AfterCommitDispatcher(executor);

			Encounter created = encounter("enc-race", false);
			created.setDateCreated(new Date());
			RecordProjector.project(new EncounterRecordSerializer(), created, false, slowIndexer, realDispatcher);
			assertTrue("create projection entered slow embedder", embedEntered.await(2, TimeUnit.SECONDS));

			Encounter voided = encounter("enc-race", true);
			voided.setDateCreated(created.getDateCreated());
			RecordProjector.project(new EncounterRecordSerializer(), voided, false, slowIndexer, realDispatcher);

			releaseEmbed.countDown();
			executor.stop();

			assertEquals("voided record must not remain indexed after async pipeline drains",
			    0L, store.countByType("encounter"));
			assertTrue("voided record must not appear in patient chart",
			    store.findAllByPatient("patient-uuid").isEmpty());
		}
		finally {
			executor.stop();
		}
	}

	@Test
	public void project_obsGroupSaveFollowedByMemberVoid_keepsMemberDeleted() throws Exception {
		// Multi-node trees (Obs groups) must dispatch each member under its own orderingKey so a
		// subsequent void of an individual member still serializes behind the group's index write.
		SyncExecutor executor = new SyncExecutor(2);
		executor.start();
		try (LuceneBackendStore store = new LuceneBackendStore(tempFolder.newFolder("lucene-obs").toPath())) {
			QueryStoreServiceImpl qs = new QueryStoreServiceImpl();
			qs.setBackend(store);
			CountDownLatch embedEntered = new CountDownLatch(1);
			CountDownLatch releaseEmbed = new CountDownLatch(1);
			RecordIndexer slowIndexer = new RecordIndexer(qs, blockingEmbedder(embedEntered, releaseEmbed));
			AfterCommitDispatcher realDispatcher = new AfterCommitDispatcher(executor);

			Obs group = new Obs();
			group.setUuid("obs-group");
			Patient patient = new Patient();
			patient.setUuid("patient-uuid");
			group.setPerson(patient);
			group.setObsDatetime(new Date());
			group.setDateCreated(new Date());

			Obs member = new Obs();
			member.setUuid("obs-member");
			member.setPerson(patient);
			member.setObsDatetime(new Date());
			member.setDateCreated(group.getDateCreated());
			member.setValueText("120/80");
			org.openmrs.Concept concept = new org.openmrs.Concept();
			concept.setUuid("concept-bp");
			org.openmrs.ConceptName name = new org.openmrs.ConceptName("Blood pressure", java.util.Locale.ENGLISH);
			name.setLocalePreferred(true);
			concept.addName(name);
			member.setConcept(concept);
			group.addGroupMember(member);

			RecordProjector.project(new ObsRecordSerializer(), group, false, slowIndexer, realDispatcher);
			assertTrue("group member entered slow embedder", embedEntered.await(2, TimeUnit.SECONDS));

			member.setVoided(true);
			RecordProjector.project(new ObsRecordSerializer(), member, false, slowIndexer, realDispatcher);

			releaseEmbed.countDown();
			executor.stop();

			assertEquals("voided group member must not remain indexed", 0L, store.countByType("obs"));
		}
		finally {
			executor.stop();
		}
	}

	@Test
	public void project_conditionEditReplacementThenImmediateVoid_keepsReplacementDeletedInLucene() throws Exception {
		// Editing a Condition voids the original and saves a replacement under a new UUID. The
		// replacement must be dispatched after commit under its own orderingKey so a rapid void of
		// the replacement queues behind its index on the replacement's lane instead of overtaking it
		// from another lane while the original lane embeds.
		SyncExecutor executor = new SyncExecutor(2);
		executor.start();
		try (LuceneBackendStore store = new LuceneBackendStore(tempFolder.newFolder("lucene-cond").toPath())) {
			QueryStoreServiceImpl qs = new QueryStoreServiceImpl();
			qs.setBackend(store);
			CountDownLatch embedEntered = new CountDownLatch(1);
			CountDownLatch releaseEmbed = new CountDownLatch(1);
			RecordIndexer slowIndexer = new RecordIndexer(qs, blockingEmbedder(embedEntered, releaseEmbed));
			AfterCommitDispatcher realDispatcher = new AfterCommitDispatcher(executor);

			Patient patient = new Patient();
			patient.setUuid("patient-uuid");
			CodedOrFreeText name = new CodedOrFreeText();
			name.setNonCoded("Hypertension");

			Condition original = new Condition();
			original.setUuid("cond-1");
			original.setPatient(patient);
			original.setCondition(name);
			original.setDateCreated(new Date());

			Condition replacement = new Condition();
			replacement.setUuid("cond-2");
			replacement.setPatient(patient);
			replacement.setCondition(name);
			replacement.setDateCreated(new Date());

			ConditionRecordSerializer serializer = new ConditionRecordSerializer() {
				@Override
				public List<Condition> replacementsOf(Condition voided) {
					return Collections.singletonList(replacement);
				}
			};

			TransactionSynchronizationManager.initSynchronization();
			try {
				RecordProjector.project(serializer, original, false, slowIndexer, realDispatcher);
				original.setVoided(true);
				for (TransactionSynchronization s : TransactionSynchronizationManager.getSynchronizations()) {
					s.afterCommit();
				}
			}
			finally {
				TransactionSynchronizationManager.clearSynchronization();
			}

			assertTrue("replacement entered slow embedder", embedEntered.await(2, TimeUnit.SECONDS));

			replacement.setVoided(true);
			RecordProjector.project(serializer, replacement, false, slowIndexer, realDispatcher);

			releaseEmbed.countDown();
			executor.stop();

			assertEquals("voided replacement must not remain indexed", 0L, store.countByType("condition"));
			assertTrue("voided replacement must not appear in patient chart",
			    store.findAllByPatient("patient-uuid").isEmpty());
		}
		finally {
			if (TransactionSynchronizationManager.isSynchronizationActive()) {
				TransactionSynchronizationManager.clearSynchronization();
			}
			executor.stop();
		}
	}

	private static EmbeddingProvider blockingEmbedder(CountDownLatch entered, CountDownLatch release) {
		return new EmbeddingProvider() {
			@Override
			public int getDimensions() {
				return 8;
			}

			@Override
			public float[] embed(String text) {
				entered.countDown();
				try {
					release.await(2, TimeUnit.SECONDS);
				}
				catch (InterruptedException e) {
					Thread.currentThread().interrupt();
				}
				return new float[8];
			}
		};
	}

	private static AfterCommitDispatcher deferred(java.util.List<Runnable> pending) {
		return new AfterCommitDispatcher(new SyncExecutor()) {
			@Override
			public void dispatchPrepared(String orderingKey, java.util.function.Supplier<Runnable> prepare) {
				pending.add(() -> prepare.get().run());
			}
		};
	}

	private static Encounter encounter(String uuid, boolean voided) {
		Encounter enc = new Encounter();
		enc.setUuid(uuid);
		enc.setVoided(voided);
		enc.setEncounterDatetime(new Date());
		Patient patient = new Patient();
		patient.setUuid("patient-uuid");
		enc.setPatient(patient);
		EncounterType type = new EncounterType();
		type.setUuid("type-uuid");
		type.setName("Adult Outpatient Visit");
		enc.setEncounterType(type);
		return enc;
	}
}
