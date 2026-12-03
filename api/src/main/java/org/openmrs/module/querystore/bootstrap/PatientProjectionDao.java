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

import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Set;
import java.util.TimeZone;
import java.util.TreeSet;

import org.openmrs.api.db.hibernate.DbSessionFactory;
import org.openmrs.module.querystore.backend.JdbcSupport;

/**
 * Plain-JDBC access to {@code querystore_patient_projection}, the per-patient completeness marker: one
 * row per patient whose per-patient projection completed, naming the backend it wrote to and the
 * resource types it covered. Same connection handling as {@link BootstrapProgressDao}; the SQL is
 * portable (a replace is a delete and an insert in one transaction).
 */
public class PatientProjectionDao {

	private static final TimeZone UTC = TimeZone.getTimeZone("UTC");

	private final DbSessionFactory sessionFactory;

	public PatientProjectionDao(DbSessionFactory sessionFactory) {
		this.sessionFactory = sessionFactory;
	}

	/** A recorded completed projection of one patient. */
	public static final class Projection {

		private final String backend;

		private final Set<String> resourceTypes;

		private final Instant completedAt;

		public Projection(String backend, Collection<String> resourceTypes, Instant completedAt) {
			this.backend = backend;
			this.resourceTypes = Collections.unmodifiableSet(new LinkedHashSet<String>(resourceTypes));
			this.completedAt = completedAt;
		}

		/** The {@code querystore.backend} the projection wrote to. */
		public String getBackend() {
			return backend;
		}

		/** The resource types it projected. */
		public Set<String> getResourceTypes() {
			return resourceTypes;
		}

		public Instant getCompletedAt() {
			return completedAt;
		}
	}

	/** The recorded projection of this patient, or {@code null} when none is recorded. */
	public Projection find(String patientUuid) {
		try {
			return JdbcSupport.inTransaction(sessionFactory, conn -> {
				try (PreparedStatement ps = conn.prepareStatement("SELECT backend, resource_types, completed_at "
				        + "FROM querystore_patient_projection WHERE patient_uuid = ?")) {
					ps.setString(1, patientUuid);
					try (ResultSet rs = ps.executeQuery()) {
						if (!rs.next()) {
							return null;
						}
						Timestamp completed = rs.getTimestamp("completed_at", Calendar.getInstance(UTC));
						return new Projection(rs.getString("backend"), splitTypes(rs.getString("resource_types")),
						        completed == null ? null : completed.toInstant());
					}
				}
			});
		}
		catch (RuntimeException e) {
			throw new IllegalStateException("Could not read the recorded projection of a patient", e);
		}
	}

	/** Records a completed projection of this patient, replacing any earlier one. */
	public void save(String patientUuid, Projection projection) {
		try {
			JdbcSupport.inTransaction(sessionFactory, conn -> {
				try (PreparedStatement delete = conn
				        .prepareStatement("DELETE FROM querystore_patient_projection WHERE patient_uuid = ?")) {
					delete.setString(1, patientUuid);
					delete.executeUpdate();
				}
				try (PreparedStatement insert = conn.prepareStatement("INSERT INTO querystore_patient_projection "
				        + "(patient_uuid, backend, resource_types, completed_at) VALUES (?, ?, ?, ?)")) {
					insert.setString(1, patientUuid);
					insert.setString(2, projection.getBackend());
					insert.setString(3, joinTypes(projection.getResourceTypes()));
					insert.setTimestamp(4, Timestamp.from(projection.getCompletedAt()), Calendar.getInstance(UTC));
					insert.executeUpdate();
				}
			});
		}
		catch (RuntimeException e) {
			throw new IllegalStateException("Could not record the projection of a patient", e);
		}
	}

	/** Forgets this patient's recorded projection, if any. */
	public void delete(String patientUuid) {
		try {
			JdbcSupport.inTransaction(sessionFactory, conn -> {
				try (PreparedStatement ps = conn
				        .prepareStatement("DELETE FROM querystore_patient_projection WHERE patient_uuid = ?")) {
					ps.setString(1, patientUuid);
					ps.executeUpdate();
				}
			});
		}
		catch (RuntimeException e) {
			throw new IllegalStateException("Could not forget the recorded projection of a patient", e);
		}
	}

	/**
	 * Forgets every recorded projection another backend wrote.
	 *
	 * @return how many were forgotten
	 */
	public int deleteOtherBackends(String backend) {
		try {
			return JdbcSupport.inTransaction(sessionFactory, conn -> {
				try (PreparedStatement ps = conn
				        .prepareStatement("DELETE FROM querystore_patient_projection WHERE backend <> ?")) {
					ps.setString(1, backend);
					return ps.executeUpdate();
				}
			});
		}
		catch (RuntimeException e) {
			throw new IllegalStateException("Could not forget the projections other backends recorded", e);
		}
	}

	// Resource type names are validated lower-case identifiers (ResourceTypeNames), so a comma never
	// occurs in one. Sorted, so the same set always reads the same.
	static String joinTypes(Collection<String> types) {
		return String.join(",", new TreeSet<String>(types));
	}

	static Set<String> splitTypes(String joined) {
		if (joined == null || joined.isEmpty()) {
			return Collections.emptySet();
		}
		return new LinkedHashSet<String>(Arrays.asList(joined.split(",")));
	}
}
