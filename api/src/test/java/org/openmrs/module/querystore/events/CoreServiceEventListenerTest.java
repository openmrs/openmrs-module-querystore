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

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import java.util.Date;

import org.junit.Before;
import org.junit.Test;
import org.openmrs.Encounter;
import org.openmrs.EncounterType;
import org.openmrs.Location;
import org.openmrs.Patient;
import org.openmrs.Person;
import org.openmrs.aop.event.PurgeServiceEvent;
import org.openmrs.aop.event.SaveServiceEvent;
import org.openmrs.aop.event.UnvoidServiceEvent;
import org.openmrs.aop.event.VoidServiceEvent;
import org.openmrs.person.PersonMergeLog;
import org.openmrs.module.querystore.sync.AfterCommitDispatcher;
import org.openmrs.module.querystore.sync.RecordIndexer;
import org.openmrs.module.querystore.sync.SyncTestSupport.ImmediateDispatcher;
import org.openmrs.module.querystore.sync.SyncTestSupport.RecordingService;
import org.openmrs.module.querystore.sync.SyncTestSupport.ZeroEmbedder;
import org.openmrs.module.querystore.serialization.EncounterRecordSerializer;

/**
 * Unit tests for the events consumer's routing — event-type → purge flag, serializer resolution,
 * skip cases — exercised through the real {@code on*} handlers and {@code RecordProjector}, with a
 * recording {@code QueryStoreService}. No OpenMRS context: the consumer's context seams
 * ({@code registry}, {@code indexer}, {@code dispatcher}) are overridden.
 */
public class CoreServiceEventListenerTest {

	private RecordingService service;

	private ImmediateDispatcher dispatcher;

	private TestableListener listener;

	@Before
	public void setUp() {
		service = new RecordingService();
		dispatcher = new ImmediateDispatcher();
		RecordIndexer indexer = new RecordIndexer(service, new ZeroEmbedder());
		listener = new TestableListener(indexer, dispatcher,
		    EventsTestSupport.registryOf(new EncounterRecordSerializer()), service);
	}

	@Test
	public void onSave_nonVoided_indexes() {
		listener.onSave(new SaveServiceEvent<>(encounter("e1", false)));
		assertEquals(1, service.indexed.size());
	}

	@Test
	public void onVoid_deletes() {
		// The voided flag is set before the event publishes; purge=false routing lets the flag drive
		// the per-node delete.
		listener.onVoid(new VoidServiceEvent<>(encounter("e2", true)));
		assertTrue(service.indexed.isEmpty());
		assertEquals(1, service.deleted.size());
		assertEquals("e2", service.deleted.get(0)[1]);
	}

	@Test
	public void onUnvoid_reindexes() {
		// A now-unvoided (non-voided) entity routes through purge=false and indexes — the opposite of
		// onVoid. Locks that this handler is not a delete.
		listener.onUnvoid(new UnvoidServiceEvent<>(encounter("e4", false)));
		assertEquals(1, service.indexed.size());
		assertTrue(service.deleted.isEmpty());
	}

	@Test
	public void onPurge_deletes() {
		listener.onPurge(new PurgeServiceEvent<>(encounter("e3", false)));
		assertTrue(service.indexed.isEmpty());
		assertEquals(1, service.deleted.size());
	}

	@Test
	public void unindexedDataType_isSkipped() {
		// Registry has only the Encounter serializer; a Patient resolves to no serializer.
		listener.onSave(new SaveServiceEvent<>(patient("p1")));
		assertTrue(service.indexed.isEmpty());
		assertTrue(service.deleted.isEmpty());
	}

	@Test
	public void nonDataEntity_isSkipped() {
		// Location is OpenmrsMetadata, not OpenmrsData — the projector has no path for it.
		Location location = new Location();
		location.setUuid("loc");
		listener.onSave(new SaveServiceEvent<>(location));
		assertTrue(service.indexed.isEmpty());
		assertTrue(service.deleted.isEmpty());
	}

	@Test
	public void onSave_personMergeLog_sweepsLoserAndReindexesWinner() {
		// Core fires no merge event; mergePatients ends by saving a PersonMergeLog, surfaced as
		// SaveServiceEvent<PersonMergeLog>. The consumer must sweep the merged-away patient's
		// orphaned docs and re-project the survivor's now-complete chart.
		listener.onSave(new SaveServiceEvent<>(mergeLog("winner-uuid", "loser-uuid")));

		// Reconcile must be deferred through the dispatcher (after-commit, off the clinical thread) —
		// not run inline on the merge transaction, which the heavy reindex would block.
		assertEquals(1, dispatcher.count);
		assertEquals(1, service.bulkDeletedPatients.size());
		assertEquals("loser-uuid", service.bulkDeletedPatients.get(0));
		assertEquals(java.util.Collections.singletonList("winner-uuid"), service.reindexedAfterMerge);
		// Routed to reconcile, not normal projection — the merge log itself is never indexed.
		assertTrue(service.indexed.isEmpty());
		assertTrue(service.deleted.isEmpty());
	}

	@Test
	public void onSave_personMergeLogMissingAnEnd_isInert() {
		// A malformed merge log (no loser) must not sweep nor reindex — there is nothing to reconcile.
		PersonMergeLog malformed = new PersonMergeLog();
		malformed.setWinner(person("winner-uuid"));
		listener.onSave(new SaveServiceEvent<>(malformed));

		assertTrue(service.bulkDeletedPatients.isEmpty());
		assertTrue(service.reindexedAfterMerge.isEmpty());
	}

	private static PersonMergeLog mergeLog(String winnerUuid, String loserUuid) {
		PersonMergeLog log = new PersonMergeLog();
		log.setWinner(person(winnerUuid));
		log.setLoser(person(loserUuid));
		return log;
	}

	private static Person person(String uuid) {
		Person person = new Person();
		person.setUuid(uuid);
		return person;
	}

	private static Encounter encounter(String uuid, boolean voided) {
		Encounter enc = new Encounter();
		enc.setUuid(uuid);
		enc.setVoided(voided);
		enc.setEncounterDatetime(new Date());
		enc.setPatient(patient("patient-uuid"));
		EncounterType type = new EncounterType();
		type.setUuid("type-uuid");
		type.setName("Adult Outpatient Visit");
		enc.setEncounterType(type);
		return enc;
	}

	private static Patient patient(String uuid) {
		Patient patient = new Patient();
		patient.setUuid(uuid);
		return patient;
	}

	private static final class TestableListener extends CoreServiceEventListener {

		private final RecordIndexer indexer;

		private final AfterCommitDispatcher dispatcher;

		private final SerializerRegistry registry;

		private final RecordingService queryStore;

		TestableListener(RecordIndexer indexer, AfterCommitDispatcher dispatcher, SerializerRegistry registry,
		        RecordingService queryStore) {
			this.indexer = indexer;
			this.dispatcher = dispatcher;
			this.registry = registry;
			this.queryStore = queryStore;
		}

		@Override
		SerializerRegistry registry() {
			return registry;
		}

		@Override
		RecordIndexer indexer() {
			return indexer;
		}

		@Override
		AfterCommitDispatcher dispatcher() {
			return dispatcher;
		}

		@Override
		org.openmrs.module.querystore.api.QueryStoreService queryStoreService() {
			return queryStore;
		}
	}
}
