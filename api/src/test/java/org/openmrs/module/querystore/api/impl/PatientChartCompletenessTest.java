/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.querystore.api.impl;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import java.util.stream.Stream;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.openmrs.Obs;
import org.openmrs.Patient;
import org.openmrs.api.context.Context;
import org.openmrs.api.db.hibernate.DbSessionFactory;
import org.openmrs.module.querystore.api.IndexStatus;
import org.openmrs.module.querystore.api.QueryResult;
import org.openmrs.module.querystore.api.QuerySpec;
import org.openmrs.module.querystore.backend.BackendStore;
import org.openmrs.module.querystore.backend.BackendStoreSelector;
import org.openmrs.module.querystore.backend.JdbcSupport;
import org.openmrs.module.querystore.backend.SchemaSpec;
import org.openmrs.module.querystore.backend.lucene.LuceneBackendStore;
import org.openmrs.module.querystore.bootstrap.BootstrapProgress;
import org.openmrs.module.querystore.bootstrap.BootstrapProgressDao;
import org.openmrs.module.querystore.bootstrap.BootstrapServiceImpl;
import org.openmrs.module.querystore.bootstrap.EncounterBootstrapper;
import org.openmrs.module.querystore.bootstrap.ObsBootstrapper;
import org.openmrs.module.querystore.bootstrap.PatientBootstrapper;
import org.openmrs.module.querystore.bootstrap.PatientProjectionDao;
import org.openmrs.module.querystore.bootstrap.SynchronousLaunchers;
import org.openmrs.module.querystore.bootstrap.TypeBootstrapper;
import org.openmrs.module.querystore.embedding.EmbeddingProvider;
import org.openmrs.module.querystore.serialization.EncounterRecordSerializer;
import org.openmrs.module.querystore.serialization.ObsRecordSerializer;
import org.openmrs.module.querystore.serialization.PatientRecordSerializer;
import org.openmrs.test.BaseModuleContextSensitiveTest;
import org.springframework.beans.factory.annotation.Autowired;

/**
 * A patient never projected, whose only indexed record reached the store through sync, as the default
 * {@code querystore.bootstrap.autostart=false} leaves one. Runs against core's test data with the real
 * bootstrappers and serializers, a real Lucene index and the real completeness table: the patient does
 * not read {@code indexed} until a projection of the chart completes, and once one has, a restart
 * still reads it so.
 */
public class PatientChartCompletenessTest extends BaseModuleContextSensitiveTest {

	// The changeset's table (liquibase.xml, querystore-patient-projection-1), which the test database
	// does not run module changesets to create.
	private static final String TABLE_DDL = "CREATE TABLE IF NOT EXISTS querystore_patient_projection ("
	        + "patient_uuid CHAR(38) NOT NULL, backend VARCHAR(32) NOT NULL, resource_types TEXT NOT NULL, "
	        + "completed_at DATETIME(3) NOT NULL, PRIMARY KEY (patient_uuid))";

	private static final int CD4_COUNT = 5497;

	private static final int WEIGHT = 5089;

	@Autowired
	private DbSessionFactory sessionFactory;

	private Path indexRoot;

	private LuceneBackendStore lucene;

	@Before
	public void createStores() throws IOException {
		JdbcSupport.inTransaction(sessionFactory, conn -> {
			try (Statement stmt = conn.createStatement()) {
				stmt.executeUpdate(TABLE_DDL);
				stmt.executeUpdate("DELETE FROM querystore_patient_projection");
			}
		});
		indexRoot = Files.createTempDirectory("querystore-completeness-");
		lucene = new LuceneBackendStore(indexRoot);
		for (String type : Arrays.asList("obs", "patient", "encounter")) {
			lucene.ensureSchema(type, SchemaSpec.builder(FixedEmbedder.DIMENSIONS).build());
		}
	}

	@After
	public void closeStores() throws IOException {
		lucene.close();
		try (Stream<Path> paths = Files.walk(indexRoot)) {
			for (Path p : paths.sorted(Comparator.reverseOrder()).collect(Collectors.toList())) {
				Files.deleteIfExists(p);
			}
		}
	}

	@Test
	public void aPatientOnlySyncHasWrittenTo_readsIndexedOnlyOnceAProjectionCompletes_andAfterARestart() {
		Patient patient = Context.getPatientService().getPatient(7);
		String patientUuid = patient.getUuid();
		int coreCd4 = obsOf(patient, CD4_COUNT).size();
		assertTrue("the test data gives patient 7 CD4 counts", coreCd4 > 0);
		QueryStoreServiceImpl service = newService();

		// What sync writes when a weight obs is saved for this patient: that record, and nothing else.
		service.index(new ObsRecordSerializer().serialize(obsOf(patient, WEIGHT).get(0)));
		assertEquals(IndexStatus.NOT_INDEXED, service.getIndexStatus(patientUuid));
		assertEquals("a search does not answer from the one record", IndexStatus.PROJECTING,
		    service.query(cd4(patientUuid).wait(false).build()).getStatus());

		// The keystroke's warm projected the chart (synchronously here).
		assertEquals(IndexStatus.INDEXED, service.getIndexStatus(patientUuid));
		assertEquals(coreCd4, service.query(cd4(patientUuid).wait(false).build()).getHits().size());
		PatientProjectionDao.Projection recorded = new PatientProjectionDao(sessionFactory).find(patientUuid);
		assertNotNull(recorded);
		assertEquals("lucene", recorded.getBackend());
		assertEquals(new java.util.HashSet<String>(Arrays.asList("obs", "patient", "encounter")),
		    recorded.getResourceTypes());

		// A restart forgets everything held in memory; the record is in the database.
		QueryStoreServiceImpl restarted = newService();
		assertEquals(IndexStatus.INDEXED, restarted.getIndexStatus(patientUuid));
		assertEquals(coreCd4, restarted.query(cd4(patientUuid).wait(false).build()).getHits().size());

		// Without the record, the same documents are not taken for the whole chart.
		new PatientProjectionDao(sessionFactory).delete(patientUuid);
		assertNull(new PatientProjectionDao(sessionFactory).find(patientUuid));
		assertEquals(IndexStatus.NOT_INDEXED, newService().getIndexStatus(patientUuid));
	}

	@Test
	public void theRecordsOfOtherBackends_areForgotten_andThisBackendsKept() {
		PatientProjectionDao projections = new PatientProjectionDao(sessionFactory);
		java.time.Instant at = java.time.Instant.parse("2026-12-01T10:15:30.250Z");
		projections.save("patient-on-lucene", new PatientProjectionDao.Projection("lucene", Arrays.asList("obs", "patient"), at));
		projections.save("patient-on-mysql", new PatientProjectionDao.Projection("mysql", Arrays.asList("obs"), at));

		assertEquals(1, projections.deleteOtherBackends("lucene"));

		assertNull(projections.find("patient-on-mysql"));
		PatientProjectionDao.Projection kept = projections.find("patient-on-lucene");
		assertEquals("lucene", kept.getBackend());
		assertEquals(new java.util.HashSet<String>(Arrays.asList("obs", "patient")), kept.getResourceTypes());
		assertEquals("the completion time round-trips", at, kept.getCompletedAt());
	}

	@Test
	public void saving_replacesAPatientsEarlierRecord() {
		PatientProjectionDao projections = new PatientProjectionDao(sessionFactory);
		java.time.Instant at = java.time.Instant.parse("2026-12-01T10:15:30Z");
		projections.save("patient-1", new PatientProjectionDao.Projection("mysql", Arrays.asList("obs"), at));

		projections.save("patient-1", new PatientProjectionDao.Projection("lucene", Arrays.asList("obs", "condition"), at));

		assertEquals("lucene", projections.find("patient-1").getBackend());
	}

	private QueryStoreServiceImpl newService() {
		QueryStoreServiceImpl service = new QueryStoreServiceImpl();
		service.setBackend(lucene);
		service.setEmbeddingProvider(new FixedEmbedder());
		service.setBootstrapLauncher(SynchronousLaunchers.create());
		BootstrapServiceImpl bootstrap = new BootstrapServiceImpl();
		bootstrap.setBootstrappers(Arrays.<TypeBootstrapper<?>> asList(
		    new PatientBootstrapper(new PatientRecordSerializer(), sessionFactory),
		    new EncounterBootstrapper(new EncounterRecordSerializer(), sessionFactory),
		    new ObsBootstrapper(new ObsRecordSerializer(), sessionFactory)));
		bootstrap.setQueryStoreService(service);
		bootstrap.setEmbeddingProvider(new FixedEmbedder());
		bootstrap.setProgressDao(new NoBootstrapRun());
		bootstrap.setPatientProjectionDao(new PatientProjectionDao(sessionFactory));
		bootstrap.setBackendSelector(new BackendStoreSelector(Collections.<String, BackendStore> emptyMap()) {

			@Override
			public BackendStore getStore() {
				return lucene;
			}

			@Override
			public String currentBackendName() {
				return "lucene";
			}
		});
		service.setBootstrapServiceOverride(bootstrap);
		return service;
	}

	private static QuerySpec.Builder cd4(String patientUuid) {
		return QuerySpec.forPatient(patientUuid).query("cd4").mode(QuerySpec.Mode.KEYWORD).limit(50);
	}

	private static List<Obs> obsOf(Patient patient, int conceptId) {
		List<Obs> found = new ArrayList<Obs>();
		for (Obs o : Context.getObsService().getObservationsByPerson(patient)) {
			if (!o.getVoided() && o.getConcept().getConceptId() == conceptId) {
				found.add(o);
			}
		}
		return found;
	}

	/** The global bootstrap never ran: no progress rows. */
	private static final class NoBootstrapRun extends BootstrapProgressDao {

		private final Map<String, BootstrapProgress> rows = new HashMap<String, BootstrapProgress>();

		NoBootstrapRun() {
			super(null);
		}

		@Override
		public BootstrapProgress find(String resourceType) {
			return rows.get(resourceType);
		}

		@Override
		public List<BootstrapProgress> findAll() {
			return new ArrayList<BootstrapProgress>(rows.values());
		}

		@Override
		public void save(BootstrapProgress progress) {
			rows.put(progress.getResourceType(), progress);
		}
	}

	private static final class FixedEmbedder implements EmbeddingProvider {

		static final int DIMENSIONS = 8;

		@Override
		public int getDimensions() {
			return DIMENSIONS;
		}

		@Override
		public float[] embed(String text) {
			float[] v = new float[DIMENSIONS];
			v[0] = 1f;
			return v;
		}
	}
}
