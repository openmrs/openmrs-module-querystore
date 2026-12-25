/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.querystore.web.rest;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;

import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.junit.After;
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
import org.openmrs.api.context.Context;
import org.openmrs.api.context.ContextAuthenticationException;
import org.openmrs.api.context.UserContext;

/**
 * Each core type the patient endpoints search is gated by the privilege core's own read of that type
 * requires, taken here from the {@code @Authorized} on core's {@code get<Type>ByUuid}, so the expected
 * privilege comes from core rather than from the map under test.
 */
public class PatientRequestsTest {

	@After
	public void clearContext() {
		Context.clearUserContext();
	}

	@Test
	public void everyCoreTypeIsGatedByThePrivilegeCoresOwnReadOfItRequires() throws Exception {
		Map<String, String> expected = coreReadPrivileges();
		List<String> known = new ArrayList<String>(expected.keySet());
		List<String> wrong = new ArrayList<String>();
		for (Map.Entry<String, String> type : expected.entrySet()) {
			asCallerWithout(type.getValue());
			try {
				PatientRequests.readableTypes(type.getKey(), known);
				wrong.add(type.getKey() + ": read without " + type.getValue());
			}
			catch (ContextAuthenticationException expectedRefusal) {
				// a caller without core's read privilege is refused the type it names
			}
			if (PatientRequests.readableTypes(null, known).contains(type.getKey())) {
				wrong.add(type.getKey() + ": searched unnamed without " + type.getValue());
			}

			asCallerWithout("No Such Privilege");
			if (!PatientRequests.readableTypes(type.getKey(), known).equals(Collections.singletonList(type.getKey()))) {
				wrong.add(type.getKey() + ": refused to a caller holding " + type.getValue());
			}
		}
		assertEquals(new ArrayList<String>(), wrong);
	}

	@Test(expected = ContextAuthenticationException.class)
	public void aTypeWithNoCorePrivilege_isRefusedWhenNamed() {
		asCallerWithout("No Such Privilege");
		PatientRequests.readableTypes("appointments_appointment",
		    java.util.Arrays.asList("obs", "appointments_appointment"));
	}

	private static Map<String, String> coreReadPrivileges() throws Exception {
		Map<String, String> m = new LinkedHashMap<String, String>();
		m.put("patient", authorized(PatientService.class, "getPatientByUuid"));
		m.put("obs", authorized(ObsService.class, "getObsByUuid"));
		m.put("encounter", authorized(EncounterService.class, "getEncounterByUuid"));
		m.put("visit", authorized(VisitService.class, "getVisitByUuid"));
		m.put("condition", authorized(ConditionService.class, "getConditionByUuid"));
		m.put("diagnosis", authorized(DiagnosisService.class, "getDiagnosisByUuid"));
		m.put("allergy", authorized(PatientService.class, "getAllergyByUuid"));
		m.put("drug_order", authorized(OrderService.class, "getOrderByUuid"));
		m.put("test_order", authorized(OrderService.class, "getOrderByUuid"));
		m.put("referral_order", authorized(OrderService.class, "getOrderByUuid"));
		m.put("program", authorized(ProgramWorkflowService.class, "getPatientProgramByUuid"));
		m.put("medication_dispense", authorized(MedicationDispenseService.class, "getMedicationDispenseByUuid"));
		return m;
	}

	private static String authorized(Class<?> service, String method) throws Exception {
		Method read = service.getMethod(method, String.class);
		Authorized authorized = read.getAnnotation(Authorized.class);
		assertNotNull(service.getSimpleName() + "." + method + " declares @Authorized", authorized);
		assertEquals(service.getSimpleName() + "." + method + " requires one privilege", 1, authorized.value().length);
		return authorized.value()[0];
	}

	private static void asCallerWithout(String deniedPrivilege) {
		Context.setUserContext(new UserContext(null) {

			@Override
			public boolean hasPrivilege(String privilege) {
				return !deniedPrivilege.equals(privilege);
			}
		});
	}
}
