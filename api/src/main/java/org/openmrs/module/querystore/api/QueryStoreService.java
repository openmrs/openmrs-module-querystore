/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.querystore.api;

import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.Set;

import org.openmrs.annotation.Authorized;
import org.openmrs.api.OpenmrsService;
import org.openmrs.module.querystore.backend.BulkWriteResult;
import org.openmrs.module.querystore.backend.DocFailure;
import org.openmrs.module.querystore.backend.PatientChartRead;
import org.openmrs.module.querystore.backend.WriteResult;
import org.openmrs.module.querystore.model.ContextSlice;
import org.openmrs.module.querystore.model.ContextSliceRequest;
import org.openmrs.module.querystore.model.QueryDocument;
import org.openmrs.util.PrivilegeConstants;

/**
 * Entry point for indexing and searching the read-side projection of OpenMRS clinical data.
 * Read methods declare their required privileges via {@link Authorized}; core's authorization
 * advice enforces them at call time (ADR decision 14).
 */
public interface QueryStoreService extends OpenmrsService {

	/**
	 * Indexes a clinical record into the query store, routing it to the correct per-type index
	 * based on {@link QueryDocument#getResourceType()}. Internal: invoked by the sync pipeline,
	 * not by consumers.
	 *
	 * <p>Returns a non-null {@link WriteResult} describing whether the write actually landed.
	 * Callers that track persistence accuracy (notably the bootstrap dispatcher, whose
	 * {@code documents_indexed} counter must reflect confirmed writes, not just "the call didn't
	 * throw") MUST consult {@link WriteResult#isSucceeded()} before counting the write as
	 * successful. A returned failure carries the per-doc
	 * {@link org.openmrs.module.querystore.backend.DocFailure} so the caller can log specifics.
	 * Implementations MUST return a {@code WriteResult} (success or failed), never {@code null} —
	 * a null return would NPE inside the bootstrap dispatcher and silently abort the type's run.
	 * Throws {@link IllegalStateException} when the backend isn't wired — a misconfiguration that
	 * the caller should surface, not silently absorb.
	 */
	WriteResult index(QueryDocument document);

	/**
	 * Indexes a batch of clinical records in one backend round-trip, routing each to its per-type
	 * index. Internal: invoked by the bootstrap dispatcher to avoid the per-document commit that
	 * dominates backfill wall-clock (one transaction/commit per record — see ADR Decision 3). The
	 * documents need not share a resource type; the backend groups them.
	 *
	 * <p>Returns a non-null {@link BulkWriteResult} whose {@link BulkWriteResult#getSucceeded()} is
	 * the count of confirmed writes and whose {@link BulkWriteResult#getFailures()} carries the
	 * per-doc {@link org.openmrs.module.querystore.backend.DocFailure}s. Like {@link #index}, the
	 * caller MUST consult the result rather than treating "did not throw" as success, and
	 * implementations MUST NOT return {@code null}. An empty input list returns an empty result
	 * (zero requested, zero succeeded) without touching the backend. Throws
	 * {@link IllegalStateException} when the backend isn't wired.
	 *
	 * <p>A {@code default} so existing implementers (test doubles, out-of-tree services) keep
	 * compiling and get a correct — if unbatched — fallback that loops {@link #index}; the production
	 * {@code QueryStoreServiceImpl} overrides it with a single batched backend round-trip, which is
	 * the throughput win the bootstrap needs.
	 */
	default BulkWriteResult bulkIndex(List<QueryDocument> documents) {
		if (documents == null || documents.isEmpty()) {
			return new BulkWriteResult(0, 0, new ArrayList<DocFailure>());
		}
		int succeeded = 0;
		List<DocFailure> failures = new ArrayList<DocFailure>();
		for (QueryDocument doc : documents) {
			WriteResult result = index(doc);
			if (result != null && result.isSucceeded()) {
				succeeded++;
			} else if (result != null) {
				failures.add(result.getFailure());
			} else {
				// index() MUST NOT return null (see its contract). Count a violation as a failure
				// rather than silently dropping it, so succeeded + failures.size() == requested holds.
				failures.add(new DocFailure(doc == null ? null : doc.getResourceType(),
				        doc == null ? null : doc.getResourceUuid(),
				        "index() returned null (SPI contract violation)", false));
			}
		}
		return new BulkWriteResult(documents.size(), succeeded, failures);
	}

	/**
	 * Removes the document with the given resource UUID from the given per-type index. Internal:
	 * invoked by the sync pipeline, not by consumers.
	 */
	void delete(String resourceType, String resourceUuid);

	/**
	 * Removes every document keyed by {@code patientUuid} across every per-type index. Internal:
	 * invoked by the events sync consumer on a patient {@code PurgeServiceEvent} (and any future
	 * REST/admin caller) so the read store doesn't retain PHI past the core deletion.
	 * Iterates the cross-session-merged set of indexes/tables on the configured backend, mirroring
	 * the discovery contract of {@code searchByPatient} and {@code existsByPatient}.
	 *
	 * @return the backend's result, with a failure per index or table whose delete failed (its
	 *         documents are still there); a caller that must know the chart is gone checks it
	 */
	BulkWriteResult bulkDeleteByPatient(String patientUuid);

	/**
	 * The stored {@code last_modified} of each given record of one type, keyed by resource uuid; a
	 * record not stored is absent. Used by the sync pipeline's bootstrap, like {@link #index}, and so
	 * not {@code @Authorized}. The default reports none, which makes a caller re-project every record.
	 */
	default Map<String, Instant> findStoredVersions(String resourceType, List<String> resourceUuids) {
		return Collections.emptyMap();
	}

	/**
	 * Hybrid (BM25 + semantic) search within a patient's chart.
	 *
	 * <p>Cold-patient side effect: when no documents are indexed for {@code patientUuid}, the call
	 * synchronously projects that patient's clinical data before running the search (ADR Open
	 * Question: Initial backfill / bootstrap, "Lazy per-patient projection"). First touch on a
	 * never-indexed patient can therefore block for seconds while serialization and embedding run;
	 * subsequent calls return at steady-state latency. Consumers needing predictable response on
	 * every call should pre-bootstrap or schedule periodic backfills.
	 */
	@Authorized(PrivilegeConstants.GET_PATIENTS)
	List<QueryDocument> searchByPatient(String patientUuid, String query, int limit);

	/**
	 * Hybrid (BM25 + semantic) search across all clinical record types.
	 */
	@Authorized(PrivilegeConstants.GET_PATIENTS)
	List<QueryDocument> search(String query, int limit);

	/**
	 * Returns every indexed document for the patient — no relevance ranking, no caller-supplied
	 * limit — ordered by {@code record_date} descending with {@code (resource_type, resource_uuid)}
	 * as the deterministic tie-breaker (ADR Decision 15). Backs the full-chart-to-LLM consumer
	 * pattern: the entire patient chart is passed to a model that does its own reasoning instead
	 * of a question-conditioned relevance retrieval. A tier-specific cap applies on Elasticsearch —
	 * see the operational caveats below.
	 *
	 * <p>Cold-patient side effect: identical to {@link #searchByPatient(String, String, int)} —
	 * when no documents are indexed for {@code patientUuid}, the call synchronously projects the
	 * patient's clinical data before returning. First touch on a never-indexed patient blocks for
	 * seconds while serialization and embedding run; subsequent calls return at steady-state
	 * latency. Same one-time cost paid by whichever method first touches the patient.
	 *
	 * <p><b>Sticky partial chart on first-touch failure.</b> If the per-patient projection succeeds
	 * for some resource types but throws for others (e.g. a transient core-DB hiccup during the
	 * Obs scan), the index ends up with a partial chart for that patient. The next call sees
	 * {@code existsByPatient() == true} (the succeeded types are present), short-circuits the
	 * cold-bootstrap path, and returns the partial chart without retrying the failed types. The
	 * patient stays under-projected until the global scheduled scan re-runs (or a write event for
	 * a failed-type resource triggers single-doc indexing). Operators monitoring querystore should
	 * watch for the "Per-patient projection of {type} failed" WARN log as the signal of an
	 * under-projected patient; the patient's uuid is on a companion DEBUG line.
	 * A per-type-per-patient retry marker is tracked under
	 * the ADR's "Lazy per-patient projection" open question.
	 *
	 * <p>Token-budget enforcement is the consumer's responsibility — v1 returns whatever the index
	 * holds. A patient with a decade of vitals can produce thousands of documents totalling
	 * megabytes of text; downstream recency caps or per-type filtering live in prompt assembly,
	 * not here.
	 *
	 * <p><b>ES tier caveat (v1):</b> the Elasticsearch backend issues a single wildcard search
	 * with {@code size = 10 000} (the default {@code max_result_window}); patients with more
	 * documents receive the most-recent slice and the backend emits a WARN. This legacy list-only
	 * method cannot expose that loss; completeness-sensitive consumers must use
	 * {@link #getPatientChartRead(String)}. MySQL and Lucene are unbounded. PIT plus
	 * {@code search_after} pagination remains deferred to v1.1.
	 */
	@Authorized(PrivilegeConstants.GET_PATIENTS)
	List<QueryDocument> getPatientChart(String patientUuid);

	/**
	 * Patient-scoped query with a retrieval mode, type filter, sort, collapse-by-concept, facets and
	 * paging (prototype consumer API for the omnibar; see {@link QuerySpec}). Same authorization as
	 * {@link #searchByPatient}. A cold patient is projected first when {@link QuerySpec#isWait()},
	 * else answered at once with its {@link IndexStatus}: a background warm is started where one can
	 * be, and a patient whose last warm failed is retried only once its retry backoff has run out
	 * (see {@link #warm}). A {@link IndexStatus#PROJECTING} chart is searched over the types its
	 * projection has finished; a {@link IndexStatus#FAILED} or {@link IndexStatus#NOT_INDEXED} one gets
	 * an empty result.
	 * Throws {@link IllegalArgumentException} for a type no
	 * provider registers.
	 *
	 * <p>A {@code default} so existing implementers (test doubles) keep compiling, mirroring
	 * {@link #bulkIndex}; the production {@code QueryStoreServiceImpl} overrides it.
	 */
	@Authorized(PrivilegeConstants.GET_PATIENTS)
	default QueryResult query(QuerySpec spec) {
		throw new UnsupportedOperationException("query is not implemented by " + getClass().getName());
	}

	/** Whether the patient's chart is indexed, being projected, or not indexed. */
	@Authorized(PrivilegeConstants.GET_PATIENTS)
	default IndexStatus getIndexStatus(String patientUuid) {
		throw new UnsupportedOperationException("getIndexStatus is not implemented by " + getClass().getName());
	}

	/**
	 * Starts projecting a never-indexed patient on a background thread and returns at once.
	 * Idempotent: an indexed patient, or one already being projected, starts nothing. A patient whose
	 * last warm failed ({@link IndexStatus#FAILED}) is retried with a full re-projection, once a backoff
	 * has run out: 30 seconds after one failure, doubling with each failure in a row, at most an hour
	 * ({@code BootstrapLauncher.millisUntilRetry}). Returns the
	 * status after the call; {@link IndexStatus#NOT_INDEXED} or {@link IndexStatus#FAILED} means
	 * nothing could be started (the daemon isn't up yet, too many warms are running, or a failed
	 * patient's backoff has not run out) and the
	 * caller may retry.
	 */
	@Authorized(PrivilegeConstants.GET_PATIENTS)
	default IndexStatus warm(String patientUuid) {
		throw new UnsupportedOperationException("warm is not implemented by " + getClass().getName());
	}

	/**
	 * How long until a warm may retry this patient's failed chart, in milliseconds: 0 when it may now,
	 * or the chart has not failed. What {@code POST warm} puts in {@code Retry-After} while it waits.
	 */
	@Authorized(PrivilegeConstants.GET_PATIENTS)
	default long getRetryAfterMillis(String patientUuid) {
		return 0;
	}

	/**
	 * Deletes the patient's documents and re-projects every type, under the per-patient lock and
	 * inside a projection slot: the bounded form of {@code BootstrapService.reindexPatient}, for a
	 * request thread. Returns the patient's status after it ran ({@link IndexStatus#INDEXED}, or
	 * {@link IndexStatus#FAILED} when a type failed), or {@link IndexStatus#NOT_INDEXED} when no slot
	 * came free within {@code querystore.projection.syncWaitSeconds} and nothing ran.
	 */
	@Authorized(PrivilegeConstants.MANAGE_GLOBAL_PROPERTIES)
	default IndexStatus reindex(String patientUuid) {
		throw new UnsupportedOperationException("reindex is not implemented by " + getClass().getName());
	}

	/**
	 * {@link #reindex}, for the sync thread that reconciles a patient merge: marks the winner's old
	 * documents pending delete before anything else, so no search serves the rows it is about to
	 * delete, then deletes and re-projects them as a projection the patient endpoints see, reading
	 * {@link IndexStatus#PROJECTING} while it runs and {@link IndexStatus#FAILED} if it throws. It
	 * takes no projection slot (the sync pool's threads bound it) and waits as long as a projection
	 * of the patient already in flight takes, rather than give up and leave the merge unreconciled.
	 * A failure is recorded, then rethrown; a wait interrupted before the reindex runs is recorded as a
	 * failure too, and returns.
	 */
	@Authorized(PrivilegeConstants.MANAGE_GLOBAL_PROPERTIES)
	default void reindexAfterMerge(String patientUuid) {
		throw new UnsupportedOperationException("reindexAfterMerge is not implemented by " + getClass().getName());
	}

	/**
	 * Full patient-chart read with an explicit backend completeness signal. Existing in-JVM
	 * consumers that only need records may continue to use {@link #getPatientChart(String)}.
	 */
	@Authorized(PrivilegeConstants.GET_PATIENTS)
	default PatientChartRead getPatientChartRead(String patientUuid) {
		// A legacy implementation can preserve its complete record list but cannot prove that every
		// configured resource type finished projecting. Fail closed on that separate claim.
		return new PatientChartRead(getPatientChart(patientUuid), false, false);
	}

	/**
	 * Returns the tier-tagged context slice for one patient and question — the single
	 * implementation of the provider-neutral context-selection invariants (ADR Decision 17;
	 * conformance family {@code context_policy} in dual-provider-conformance.v1). Selection
	 * tiers, by priority: {@code mandatory} (patient record, allergies, active conditions),
	 * {@code exact} (explicit UUIDs, dates, namespaced codes, labeled identifiers, and quoted phrases),
	 * {@code typed} (caller-declared typed-complete resource types), {@code recency_anchor}
	 * (newest chart records, only when {@code request.temporal}), {@code similarity}
	 * (ranked-search hits for {@code question}), {@code panel} (obs-group family completion).
	 * Records keep {@link #getPatientChart}'s {@code record_date}-desc order, each appearing
	 * once under its highest tier.
	 *
	 * <p>When {@link ContextSliceRequest#isInterpretQuestion()} is enabled, QueryStore derives
	 * typed scope and temporal intent from the raw question and unions them with the caller's
	 * explicit additions. Either way, the similarity leg searches the question with the patient
	 * left out and lab panels expanded (ADR Decision 18). Prompt composition and token
	 * budgeting stay in the consumer; {@code mandatory}, {@code exact}, {@code typed}, and
	 * {@code panel} records are protected there. A ranked-search
	 * failure or blank question degrades to the policy tiers alone; cold-patient lazy bootstrap
	 * and the ES full-chart cap behave exactly as {@link #getPatientChart} (a capped chart is
	 * surfaced via {@link org.openmrs.module.querystore.model.ContextSlice#isChartTruncated}).
	 */
	@Authorized(PrivilegeConstants.GET_PATIENTS)
	default ContextSlice getContextSlice(String patientUuid, String question, ContextSliceRequest request) {
		throw new UnsupportedOperationException("Context slices are not supported by this QueryStoreService implementation");
	}

	/**
	 * The core resource types the calling user holds no core read privilege for, which every read
	 * here withholds from them (ADR Decision 14 point 4), in a stable order. A consumer whose chart
	 * reaches its reader through another account, such as an agent with its own QueryStore login,
	 * asks this before handing that reader the caller's question.
	 */
	@Authorized(PrivilegeConstants.GET_PATIENTS)
	default Set<String> getTypesWithheldFromCaller() {
		throw new UnsupportedOperationException("Withheld types are not reported by this QueryStoreService implementation");
	}
}
