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

import java.util.Locale;

/**
 * Whether a patient's chart is in the read store yet. Checked in this order, so a patient whose
 * background projection has written some types but not all reads as {@link #PROJECTING}, not
 * {@link #INDEXED}, and one whose warm failed partway reads as {@link #FAILED}.
 */
public enum IndexStatus {

	/** A background warm ({@link QueryStoreService#warm}) is projecting the chart now. */
	PROJECTING,

	/**
	 * The last background warm failed (it threw, or finished with nothing indexed) and none has
	 * succeeded since. A warm retries it.
	 */
	FAILED,

	/**
	 * The patient's whole chart is indexed: it has documents, and a projection of the chart, or the
	 * global bootstrap, completed (recorded, so it holds across a restart).
	 */
	INDEXED,

	/**
	 * No projection is running and the chart is not known to be whole: nothing is indexed, or only
	 * records sync wrote one at a time for a patient never projected. A warm projects it.
	 */
	NOT_INDEXED;

	/** Wire form: {@code indexed}, {@code projecting}, {@code failed}, {@code not_indexed}. */
	public String wireName() {
		return name().toLowerCase(Locale.ROOT);
	}
}
