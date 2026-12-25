/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.querystore;

import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.regex.Pattern;

import org.openmrs.module.querystore.backend.DocFailure;

/**
 * Single source of truth for the per-record skip log line emitted whenever a write does not land
 * (bootstrap and sync alike). The line is grep-able by the {@code [querystore-skip]} token and
 * carries {@code key=value} fields so an operator (or log-shipper) can extract the per-record
 * context — layer, resource type, resource uuid, retryable hint, and what failed — without parsing
 * prose. The reason names the failure; it never quotes an exception's or the backend's message,
 * which a WARN line does not carry (call sites log that at DEBUG).
 *
 * <p>This is the deliberately minimal alternative to a durable failures table (see fix #3 scope
 * discussion in the commit history): no schema, no API surface, no automated retry. Operators
 * recovering from a transient backend incident can still locate the affected records by grepping
 * {@code openmrs.log} for {@code [querystore-skip]}, filter by {@code retryable=true}, and feed
 * the resulting uuids back through whatever re-projection path they have available (today: delete
 * the row from {@code querystore_bootstrap_progress} and restart so the next bootstrap re-walks).
 *
 * <p>A patient's or an encounter's uuid renders as {@link #OMITTED}: those skips are found by type,
 * and the uuid is available at DEBUG where a call site logs one.
 */
public final class SkipLogFormat {

	/**
	 * Operator-facing grep tag every skip line starts with. External log shippers / alerting rules
	 * match on this literal; treat it as a stable token across releases. The
	 * {@code skipTagConstantMatchesEmittedPrefix} test pins this to the emitted prefix so a
	 * mismatched edit between the constant and the format string surfaces in CI.
	 */
	public static final String LOG_SKIP_TAG = "[querystore-skip]";

	/** Stands in for a uuid a WARN line must not carry. */
	public static final String OMITTED = "<omitted>";

	/** The reason a skip line gives for a write the backend refused; its message goes to DEBUG. */
	public static final String BACKEND_REFUSED = "the backend refused the write (its message at DEBUG)";

	// Resource types whose uuid identifies a patient or an encounter. WARN reaches production logs by
	// default, so these uuids appear only at DEBUG, like the [QSEVAL] retrieval lines.
	private static final Set<String> IDENTIFYING_TYPES = new HashSet<String>(Arrays.asList("patient", "encounter"));

	private static final Pattern UUID_PATTERN = Pattern
	        .compile("[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}");

	private SkipLogFormat() {
	}

	/**
	 * The uuid as a WARN line may show it: {@link #OMITTED} when it is a patient's or an encounter's,
	 * else unchanged. Use at every WARN site that names a record by type and uuid.
	 */
	public static String loggableUuid(String resourceType, String uuid) {
		return uuid != null && IDENTIFYING_TYPES.contains(resourceType) ? OMITTED : uuid;
	}

	/**
	 * Convenience overload for the WriteResult-failed call sites that already hold a {@link
	 * DocFailure}. Reads resource type, resource uuid and retryable hint off the failure object so the
	 * call sites don't repeat the {@code f != null ? f.getX() : null} ternary pair; the reason is
	 * {@link #BACKEND_REFUSED}, since the failure's error message is the backend's exception text. The catch-RuntimeException site has no DocFailure and uses the explicit-args
	 * overload below.
	 *
	 * @param layer "bootstrap" or "sync"
	 * @param f     the backend's per-doc failure; may be null when the WriteResult was failed but
	 *              carried no DocFailure (the {@code WriteResult.failed(null)} edge case is
	 *              theoretically possible per the API)
	 */
	public static String format(String layer, DocFailure f) {
		if (f == null) {
			return format(layer, null, null, null, null);
		}
		return format(layer, f.getResourceType(), f.getResourceUuid(), f.isRetryable(), BACKEND_REFUSED);
	}

	/**
	 * Builds the skip-log message body. The returned string is intended to be passed verbatim to
	 * {@code log.warn(...)}; the layout adds the timestamp and class context.
	 *
	 * @param layer "bootstrap" or "sync" — names the write path that observed the failure
	 * @param resourceType the document's resource type (e.g. "condition")
	 * @param resourceUuid the document's resource uuid; may be null on degenerate inputs
	 * @param retryable    the backend's retryable hint, or null when the path doesn't have one
	 *                     (e.g. a catch-everything RuntimeException that didn't surface a
	 *                     {@link DocFailure}). <b>Do not pass {@code Boolean.FALSE} to mean
	 *                     "unknown"</b>: {@code false} renders as the backend's explicit
	 *                     non-retryable verdict, which downstream alerting rules treat
	 *                     differently from {@code unknown}.
	 * @param reason       what failed, in the module's own words, never an exception's or the
	 *                     backend's message; null renders as {@code "no failure detail"} so the
	 *                     parser still sees a value
	 */
	public static String format(String layer, String resourceType, String resourceUuid,
	                            Boolean retryable, String reason) {
		StringBuilder sb = new StringBuilder(128);
		sb.append(LOG_SKIP_TAG)
		        .append(" layer=").append(layer)
		        .append(" type=").append(resourceType)
		        .append(" uuid=").append(loggableUuid(resourceType, resourceUuid))
		        .append(" retryable=").append(retryable == null ? "unknown" : retryable.toString())
		        .append(" reason=\"").append(sanitizeReason(reason))
		        .append('"');
		return sb.toString();
	}

	/** Replaces every uuid in {@code text} with {@code <uuid>}; null stays null. */
	public static String scrubUuids(String text) {
		return text == null ? null : UUID_PATTERN.matcher(text).replaceAll("<uuid>");
	}

	/**
	 * Keeps each emitted skip event on one log4j entry with balanced quoting, and keeps uuids out of
	 * the free-text reason (the structured {@code uuid=} field says which record). Stack traces ride
	 * the {@code Throwable} argument to {@code log.warn(msg, t)} unaffected.
	 */
	private static String sanitizeReason(String reason) {
		if (reason == null) {
			return "no failure detail";
		}
		// A backend or Hibernate message can quote any uuid, a patient's included.
		return scrubUuids(reason).replace('\n', ' ').replace('\r', ' ').replace('"', '\'');
	}
}
