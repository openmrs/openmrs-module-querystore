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

import java.lang.reflect.Method;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.TreeMap;

import org.junit.Test;
import org.openmrs.annotation.Authorized;
import org.openmrs.api.ConditionService;
import org.openmrs.api.DiagnosisService;
import org.openmrs.api.EncounterService;
import org.openmrs.api.MedicationDispenseService;
import org.openmrs.api.ObsService;
import org.openmrs.api.OrderService;
import org.openmrs.api.PatientService;
import org.openmrs.api.ProgramWorkflowService;
import org.openmrs.api.VisitService;

/**
 * The service's per-type read privileges (Decision 14 point 4), which every read and {@code query()}
 * keep a caller to, are the privileges core's own {@code get<Type>ByUuid} requires, read here from its
 * {@code @Authorized} so the expectation comes from core rather than from the map under test.
 */
public class CoreReadPrivilegesTest {

	@Test
	public void eachCoreTypeMapsToThePrivilegeCoresOwnReadOfItRequires() throws Exception {
		Map<String, String> expected = new LinkedHashMap<String, String>();
		expected.put("patient", authorized(PatientService.class, "getPatientByUuid"));
		expected.put("obs", authorized(ObsService.class, "getObsByUuid"));
		expected.put("encounter", authorized(EncounterService.class, "getEncounterByUuid"));
		expected.put("visit", authorized(VisitService.class, "getVisitByUuid"));
		expected.put("condition", authorized(ConditionService.class, "getConditionByUuid"));
		expected.put("diagnosis", authorized(DiagnosisService.class, "getDiagnosisByUuid"));
		expected.put("allergy", authorized(PatientService.class, "getAllergyByUuid"));
		expected.put("drug_order", authorized(OrderService.class, "getOrderByUuid"));
		expected.put("test_order", authorized(OrderService.class, "getOrderByUuid"));
		expected.put("referral_order", authorized(OrderService.class, "getOrderByUuid"));
		expected.put("program", authorized(ProgramWorkflowService.class, "getPatientProgramByUuid"));
		expected.put("medication_dispense", authorized(MedicationDispenseService.class, "getMedicationDispenseByUuid"));

		assertEquals(new TreeMap<String, String>(expected),
		    new TreeMap<String, String>(QueryStoreServiceImpl.CORE_READ_PRIVILEGES));
	}

	private static String authorized(Class<?> service, String method) throws Exception {
		Method read = service.getMethod(method, String.class);
		Authorized authorized = read.getAnnotation(Authorized.class);
		assertNotNull(service.getSimpleName() + "." + method + " declares @Authorized", authorized);
		assertEquals(service.getSimpleName() + "." + method + " requires one privilege", 1, authorized.value().length);
		return authorized.value()[0];
	}
}
