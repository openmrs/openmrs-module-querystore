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

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;
import org.openmrs.BaseOpenmrsData;
import org.openmrs.OpenmrsObject;
import org.openmrs.module.querystore.SafeLog;
import org.openmrs.module.querystore.SkipLogFormat;
import org.openmrs.module.querystore.api.QueryStoreService;
import org.openmrs.module.querystore.backend.BulkWriteResult;
import org.openmrs.module.querystore.backend.DocFailure;
import org.openmrs.module.querystore.embedding.EmbeddingProvider;
import org.openmrs.module.querystore.embedding.EmbeddingProviderClosedException;
import org.openmrs.module.querystore.model.QueryDocument;
import org.openmrs.module.querystore.serialization.AbstractRecordSerializer;
import org.openmrs.module.querystore.serialization.ClinicalRecordSerializer;

/**
 * Per-type backfill driver shared across resource types (ADR open question on initial bootstrap).
 * Walks core's transactional data ordered by effective dateChanged ascending, projects each
 * record through the type's {@link ClinicalRecordSerializer}, embeds the text, and writes each page
 * in one {@link QueryStoreService#bulkIndex} call — which honors the conditional-upsert-by-version
 * SPI invariant so a slow scan can't overwrite a fresher concurrent sync write.
 *
 * <p>Subclasses implement {@link #fetchPage} and {@link #getSerializer} for their entity type;
 * {@link #getResourceType}, {@link #getDateChanged}, and {@link #getUuid} default off the serializer
 * and the {@link BaseOpenmrsData}/{@link OpenmrsObject} contracts and only need overriding for
 * exotic types. The {@link #run} loop persists the cursor after each page so an interrupted scan
 * resumes without re-projecting; a page whose bulk fetch hits a dump-orphaned dangling FK is
 * recovered per-row via {@link #fetchPageSkippingPoison} instead of failing the whole type.
 */
public abstract class TypeBootstrapper<T> {

	private static final Log log = LogFactory.getLog(TypeBootstrapper.class);

	/** Page size for the paginated scan. Chosen to fit comfortably in memory across all types. */
	protected static final int PAGE_SIZE = 200;

	/** Defaults to the serializer's {@code resource_type} so a bootstrapper and its serializer can't
	 *  disagree on the resource_type they're projecting. Override only when the bootstrapper needs
	 *  a different name (no current use case). */
	public String getResourceType() {
		return getSerializer().getResourceType();
	}

	protected abstract ClinicalRecordSerializer<T> getSerializer();

	/**
	 * Returns up to {@code pageSize} records whose {@code dateChanged ?? dateCreated} is strictly
	 * after the cursor, ordered ascending with {@code uuid} as tie-breaker. Implementations
	 * typically query core via HQL. The cursor is {@code null} on the first call; treat null as
	 * "from the beginning."
	 */
	protected abstract List<T> fetchPage(Instant afterDateChanged, String afterUuid, int pageSize);

	/**
	 * Patient-scoped variant of {@link #fetchPage}: returns up to {@code pageSize} records belonging
	 * to {@code patientUuid} whose effective date is strictly after the cursor, ordered ascending
	 * with {@code uuid} as tie-breaker. Used by the lazy-per-patient projection path on cold-search
	 * (ADR Open Question: Initial backfill / bootstrap, "Lazy per-patient projection"). The default
	 * throws so a bootstrapper that has no per-patient story (e.g., reference-data types contributed
	 * via the SPI that don't carry a patient association) surfaces the no-op clearly; types that
	 * carry patient data override.
	 */
	protected List<T> fetchPageForPatient(String patientUuid, Instant afterDateChanged, String afterUuid,
	                                      int pageSize) {
		throw new UnsupportedOperationException(
		        "Per-patient fetch not implemented for " + getResourceType());
	}

	/**
	 * Returns the cursor timestamp for the entity. Default reads {@code dateChanged ?? dateCreated}
	 * via {@link AbstractRecordSerializer#lastModifiedOf} for any {@link BaseOpenmrsData} record and
	 * falls back to {@link Instant#EPOCH} (not null) so the cursor stays monotonic and a subsequent
	 * page fetch doesn't drop back to "from the beginning" semantics.
	 */
	protected Instant getDateChanged(T entity) {
		if (entity instanceof BaseOpenmrsData) {
			Instant i = AbstractRecordSerializer.lastModifiedOf((BaseOpenmrsData) entity);
			return i != null ? i : Instant.EPOCH;
		}
		return Instant.EPOCH;
	}

	/**
	 * Returns the entity's UUID for cursor tie-breaking. Default reads it via
	 * {@link OpenmrsObject#getUuid()}; subclasses override only when the entity is not an
	 * {@code OpenmrsObject} (test fixtures, exotic SPI types).
	 */
	protected String getUuid(T entity) {
		return entity instanceof OpenmrsObject ? ((OpenmrsObject) entity).getUuid() : null;
	}

	/**
	 * Number of core records this type's scan VISITS — counted under the same WHERE the scan walks
	 * ({@code voided = false} + the patient/person and {@code additionalNonNullExprs} guards). This is an
	 * UPPER BOUND on the live indexed count, not an exact target: the serializer legitimately returns
	 * {@code null} for some visited records (e.g. obs group parents whose members carry the data, or a
	 * value-less diagnosis), which are counted here but never indexed. Drift detection (ADR: Sync
	 * reliability and reconciliation) therefore reads {@code countIndexable - indexedCount} as a gap to
	 * investigate when it is large or growing, with a small stable per-type baseline expected from
	 * null-serializing records — not as exact equality. Default {@code -1} ("unknown") for a bootstrapper
	 * with no count story; {@link HibernateTypeBootstrapper} runs a {@code SELECT count(e)} mirroring its
	 * fetch WHERE.
	 */
	public long countIndexable() {
		return -1L;
	}

	public final void run(BootstrapProgress progress, QueryStoreService service, EmbeddingProvider embedder,
	                      BootstrapProgressDao progressDao) {
		run(progress, service, embedder, progressDao, false);
	}

	/**
	 * As {@link #run(BootstrapProgress, QueryStoreService, EmbeddingProvider, BootstrapProgressDao)};
	 * with {@code skipUnchanged}, a record the store already holds at its current version is neither
	 * serialized, embedded nor written. A restart's top-up walks every record changed since the last
	 * checkpoint, and steady-state sync has indexed most of them already, so re-embedding is the whole
	 * cost of the window in which the type is RUNNING. A forced re-projection must not skip: it exists
	 * to rewrite records whose stored version is current.
	 */
	public final void run(BootstrapProgress progress, QueryStoreService service, EmbeddingProvider embedder,
	                      BootstrapProgressDao progressDao, boolean skipUnchanged) {
		progress.setStatus(BootstrapStatus.RUNNING);
		if (progress.getStartedAt() == null) {
			progress.setStartedAt(Instant.now());
		}
		progress.setFailureMessage(null);
		progressDao.save(progress);

		try {
			while (true) {
				PageResult<T> page = nextPage(progress.getCursorDateChanged(), progress.getCursorUuid(), PAGE_SIZE);
				if (page == null) {
					break;
				}
				if (skipUnchanged) {
					page = page.withEntities(withoutStoredAtCurrentVersion(page.entities, service));
				}
				// Batch the writes: one bulkIndex per page instead of one index() per record avoids the
				// per-doc commit (MySQL per-row txn+fsync, Lucene segment-per-doc) that dominates backfill
				// wall-clock — ADR Decision 3. The cursor is checkpointed per page, not per record; a crash
				// mid-page re-does that page on resume, which the version-guarded upsert makes idempotent.
				progress.setDocumentsIndexed(progress.getDocumentsIndexed()
				        + projectBatch(page.entities, service, embedder).written);
				progress.setCursorDateChanged(page.nextCursorDate);
				progress.setCursorUuid(page.nextCursorUuid);
				progressDao.save(progress);
			}
			progress.setStatus(BootstrapStatus.COMPLETED);
			progress.setCompletedAt(Instant.now());
			progressDao.save(progress);
		}
		catch (RuntimeException e) {
			SafeLog.warn(TypeBootstrapper.class, "Bootstrap failed for " + getResourceType() + " at cursor "
			        + progress.getCursorDateChanged() + "/"
			        + SkipLogFormat.loggableUuid(getResourceType(), progress.getCursorUuid()), e);
			progress.setStatus(BootstrapStatus.FAILED);
			// Include the exception class so a null-message failure (NPE, ISE) is still identifiable
			// from the persisted row alone; getMessage() can be null and would store as "null".
			// Scrubbed: the row is served by GET /querystore/indexingstatus, and a message can quote a
			// patient's uuid.
			progress.setFailureMessage(e.getClass().getSimpleName() + ": " + SkipLogFormat.scrubUuids(e.getMessage()));
			progressDao.save(progress);
			throw e;
		}
	}

	/**
	 * Whether this type's version changes whenever its content does, so a record stored at its
	 * current version can be skipped by a top-up. A type opts in only when that holds, so a new or
	 * SPI type is rewritten until it is shown to. It does not hold for orders: {@code Order.hbm.xml}
	 * maps no {@code dateChanged}, so stopping an order (revise, discontinue) leaves its version at
	 * {@code dateCreated}, and core raises no event for the stopped order (openmrs-core #6197). A
	 * top-up must rewrite such a record or the stopped order keeps reading as active. Nor for
	 * patients: an identifier saved through {@code savePatientIdentifier} (REST's
	 * {@code POST /patient/{uuid}/identifier}) raises no event a serializer resolves and leaves the
	 * patient's version unchanged, so only a top-up's rewrite carries the new identifier. Nor for
	 * visits: saving an encounter into one (REST's {@code POST /encounter}) raises no Visit event and
	 * leaves the visit's version unchanged. Nor for allergies, programs and encounters: an added
	 * allergy reaction, a non-terminal program state change or a replaced encounter provider leaves
	 * the version unchanged, so if that change's sync task is dropped only a top-up's rewrite
	 * carries it.
	 */
	protected boolean versionTracksContent() {
		return false;
	}

	/** The entities whose stored version differs from their own, or that are not stored at all. */
	private List<T> withoutStoredAtCurrentVersion(List<T> entities, QueryStoreService service) {
		if (!versionTracksContent()) {
			return entities;
		}
		List<String> uuids = new ArrayList<String>(entities.size());
		for (T entity : entities) {
			String uuid = getUuid(entity);
			if (uuid != null) {
				uuids.add(uuid);
			}
		}
		Map<String, Instant> stored = service.findStoredVersions(getResourceType(), uuids);
		if (stored.isEmpty()) {
			return entities;
		}
		List<T> changed = new ArrayList<T>(entities.size());
		for (T entity : entities) {
			Instant version = stored.get(getUuid(entity));
			if (version == null || !version.equals(getDateChanged(entity))) {
				changed.add(entity);
			}
		}
		return changed;
	}

	/**
	 * Patient-scoped variant of {@link #run}: walks {@link #fetchPageForPatient} until exhausted and
	 * batch-projects each page through the serializer + embedder + bulk write path. No progress row is
	 * persisted — the per-patient path is invoked from the auto-index path on cold search and its
	 * cursor lives only for the duration of the call. Records the store holds at their current version
	 * are skipped as a top-up skips them: a patient whose projection keeps failing comes back through
	 * this walk on every read, and must not be re-embedded in full each time. Per-record serialize/embed failures are isolated
	 * by {@link #projectBatch}; a page-fetch failure propagates (the poison-page fallback that
	 * {@link #run} uses is scoped to the global scan for now — a per-patient orphan still surfaces).
	 *
	 * @return how many of the patient's records were not projected: a serialize or embed failure, or a
	 *         write the backend rejected. A null serialization is a skip by design and is not counted.
	 */
	public final int runForPatient(String patientUuid, QueryStoreService service, EmbeddingProvider embedder) {
		Instant cursor = null;
		String cursorUuid = null;
		int failed = 0;
		while (true) {
			List<T> page = fetchPageForPatient(patientUuid, cursor, cursorUuid, PAGE_SIZE);
			if (page.isEmpty()) {
				break;
			}
			T last = page.get(page.size() - 1);
			if (cursor != null && !advancesPast(getDateChanged(last), getUuid(last), cursor, cursorUuid)) {
				// The page did not end past the cursor in keyset order: rows a failed fetch left half-loaded
				// in the session come back unhydrated (epoch dates), and walking on would loop forever, on
				// the same page or between pages when such a row ends a later one.
				throw new IllegalStateException("Per-patient fetch of " + getResourceType() + " for patient "
				        + patientUuid + " did not advance past " + cursor + "/" + cursorUuid);
			}
			failed += projectBatch(withoutStoredAtCurrentVersion(page, service), service, embedder).failed;
			cursor = getDateChanged(last);
			cursorUuid = getUuid(last);
		}
		return failed;
	}

	/** Whether (date, uuid) lies strictly after the cursor in the keyset order pages are fetched in. */
	private static boolean advancesPast(Instant date, String uuid, Instant cursor, String cursorUuid) {
		int byDate = date.compareTo(cursor);
		return byDate > 0 || (byDate == 0 && uuid != null && cursorUuid != null && uuid.compareTo(cursorUuid) > 0);
	}

	/**
	 * Fetches the next page, recovering from a poison page. The fast path is the bulk {@link #fetchPage}
	 * query; if it throws — typically a dangling FK that Hibernate eager-materializes during the
	 * paginated {@code q.list()} and that no per-record skip can catch, since the failure precedes
	 * projection — it logs and delegates to {@link #fetchPageSkippingPoison}, which skips the orphan and
	 * advances the cursor past it. Returns {@code null} when the scan is exhausted (an all-poison window
	 * returns a non-null result with empty entities and an advanced cursor, so the scan continues).
	 *
	 * <p>The catch is deliberately broad (any {@code RuntimeException}, not just the orphan exception):
	 * a genuinely transient or infrastructural failure re-surfaces in the fallback's own descriptor query
	 * and propagates to {@link #run}'s catch as FAILED (re-runnable), so only rows that are individually
	 * unloadable — the actual orphans — are skipped. The fallback is the Hibernate subclass's recovery;
	 * the base default rethrows, preserving the original failure for types with no per-row story.
	 */
	private PageResult<T> nextPage(Instant cursor, String cursorUuid, int pageSize) {
		List<T> fast;
		try {
			fast = fetchPage(cursor, cursorUuid, pageSize);
		}
		catch (RuntimeException e) {
			SafeLog.warn(TypeBootstrapper.class, "Page fetch failed for " + getResourceType() + " at cursor " + cursor + "/"
			        + SkipLogFormat.loggableUuid(getResourceType(), cursorUuid)
			        + "; falling back to per-row fetch to skip dump-orphaned record(s)", e);
			return fetchPageSkippingPoison(cursor, cursorUuid, pageSize, e);
		}
		if (fast.isEmpty()) {
			return null;
		}
		T last = fast.get(fast.size() - 1);
		return new PageResult<T>(fast, getDateChanged(last), getUuid(last));
	}

	/**
	 * Poison-page recovery: invoked when {@link #fetchPage} throws because a row's eager association is a
	 * dangling FK a SQL-dump load left behind. The default rethrows {@code pageFetchError} — a backend
	 * with no per-row recovery has no way to identify the poison row and advance past it, so it preserves
	 * the original failure. {@link HibernateTypeBootstrapper} overrides to fetch {@code (uuid, date)}
	 * projections (a scalar select does not hydrate associations, so the orphan can't throw), load each
	 * entity individually skipping the ones that throw, and advance the cursor to the end of the window.
	 *
	 * @param pageFetchError the exception {@link #fetchPage} threw, rethrown by the default
	 * @return the window's loadable entities plus the next cursor, or {@code null} when exhausted
	 */
	protected PageResult<T> fetchPageSkippingPoison(Instant afterDateChanged, String afterUuid, int pageSize,
	                                                RuntimeException pageFetchError) {
		throw pageFetchError;
	}

	/** Serialize + embed every entity in the page and write the resulting documents in one
	 *  {@link QueryStoreService#bulkIndex} call. {@code written} counts confirmed writes, keeping
	 *  {@code documents_indexed} honest (writes confirmed, not "calls that didn't throw"); {@code failed}
	 *  counts the records a serialize/embed failure or a rejected write left out. A null serialization
	 *  (group-obs parent) is skipped and counted as neither. Neither failure is fatal to the scan; a
	 *  backend write failure is logged via the per-doc {@link BulkWriteResult#getFailures()}. */
	private BatchOutcome projectBatch(List<T> page, QueryStoreService service, EmbeddingProvider embedder) {
		BatchOutcome outcome = new BatchOutcome();
		List<QueryDocument> batch = new ArrayList<QueryDocument>(page.size());
		for (T entity : page) {
			QueryDocument doc;
			try {
				doc = serializeAndEmbed(entity, embedder);
			}
			catch (EmbeddingProviderClosedException e) {
				// A closed embedding provider is not a per-record failure: counting it would checkpoint
				// the cursor past records that were never indexed, so it ends the scan instead.
				throw e;
			}
			catch (RuntimeException e) {
				// retryable=null → "unknown": a thrown exception, not a DocFailure-bearing WriteResult.
				SafeLog.warn(TypeBootstrapper.class, SkipLogFormat.format("bootstrap", getResourceType(), getUuid(entity),
				        null, "the record could not be projected"), e);
				outcome.failed++;
				continue;
			}
			if (doc != null) {
				batch.add(doc);
			}
		}
		if (batch.isEmpty()) {
			return outcome;
		}
		BulkWriteResult result = service.bulkIndex(batch);
		for (DocFailure failure : result.getFailures()) {
			// Grep-able by the [querystore-skip] tag; operators filter retryable=true to find candidates
			// to re-project after a transient backend incident.
			log.warn(SkipLogFormat.format("bootstrap", failure));
			log.debug("The backend refused " + failure.getResourceType() + "/" + failure.getResourceUuid() + ": "
			        + failure.getErrorMessage());
		}
		outcome.written = result.getSucceeded();
		outcome.failed += result.getFailures().size();
		return outcome;
	}

	/** Serializes and embeds one entity into a write-ready document, or returns {@code null} where it has
	 *  nothing to index (e.g. a group-obs parent). A serialize or embed failure propagates to
	 *  {@link #projectBatch}, which logs and counts it. */
	private QueryDocument serializeAndEmbed(T entity, EmbeddingProvider embedder) {
		QueryDocument doc = getSerializer().serialize(entity);
		if (doc == null) {
			return null;
		}
		doc.setEmbedding(embedder.embed(doc.getEmbeddingInput()));
		return doc;
	}

	/** What one {@link #projectBatch} call wrote and what it left out. */
	private static final class BatchOutcome {

		int written;

		int failed;
	}

	/** A fetched page plus the cursor to resume after it. {@code entities} may be empty (an all-poison
	 *  window the fallback skipped) while {@code nextCursorDate}/{@code nextCursorUuid} still advance past
	 *  it, so the scan progresses rather than re-fetching the same poison window forever. */
	protected static final class PageResult<E> {

		final List<E> entities;

		final Instant nextCursorDate;

		final String nextCursorUuid;

		protected PageResult(List<E> entities, Instant nextCursorDate, String nextCursorUuid) {
			this.entities = entities;
			this.nextCursorDate = nextCursorDate;
			this.nextCursorUuid = nextCursorUuid;
		}

		/** The same page and cursor with only {@code kept} left to project. */
		PageResult<E> withEntities(List<E> kept) {
			return new PageResult<E>(kept, nextCursorDate, nextCursorUuid);
		}
	}
}
