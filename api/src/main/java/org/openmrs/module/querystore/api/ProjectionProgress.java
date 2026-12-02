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

import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Set;

/**
 * How far a patient's running projection has got, in resource types: {@code done} of {@code total}
 * have been projected (or have failed and been passed over). It counts types, not records, but it
 * steps once per type in a fixed order, so the time spent at each step says how much of that type
 * the patient has. It is therefore served only to a caller who can read every registered type
 * ({@link QuerySpec#isPartialResults()}).
 *
 * <p>It also names the types the projection has finished with every record written. A projecting
 * chart is searched over those alone: a type's records land a page at a time, earliest entered
 * first, so a type part way through would answer with an older value as its newest.
 */
public final class ProjectionProgress {

	private final int done;

	private final int total;

	private final Set<String> finishedTypes;

	/** Progress with no type finished yet. */
	public ProjectionProgress(int done, int total) {
		this(done, total, Collections.<String> emptySet());
	}

	public ProjectionProgress(int done, int total, Collection<String> finishedTypes) {
		this.done = done;
		this.total = total;
		this.finishedTypes = Collections.unmodifiableSet(new LinkedHashSet<>(finishedTypes));
	}

	public int getDone() {
		return done;
	}

	public int getTotal() {
		return total;
	}

	/** The types this projection has finished without leaving a record out, in the order it ran them. */
	public Set<String> getFinishedTypes() {
		return finishedTypes;
	}
}
