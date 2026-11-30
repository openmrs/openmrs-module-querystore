I found two defects against the combination rule. Neither is a regression in the shared filter: both come from the provider join, and each one applies to all three endpoints that use it. Everything else in the target list behaved as the rule says.

## Defect 1: a voided provider row with a response other than CANCELLED still matches `providerUuids`
The provider filter excludes only `response = CANCELLED` (`AppointmentDaoImpl.java`, `applyServiceProviderLocationFilters`). It never checks `providers.voided`. A provider who was removed from an appointment, so is no longer assigned, still matches if their row's response is anything other than CANCELLED.

- **Data:** appointment 602 on 2098-03-10, service A, location A, Scheduled. It has a provA row with ACCEPTED, `voided=true`, and a provB row with ACCEPTED, not voided.
- **Head:**
  - `GET /appointments?forDate=2098-03-10T00:00:00.000Z&providerUuids=<provA>` returns `[602, 603, 604, 605]`, so 602 is listed under provA.
  - The DAO calls `getAllAppointments` and `getFilteredAppointments`, which back the day view and the summary, both include 602.
  - `appointmentSummary` for March 2098 with `providerUuids=<provA>` counts 4. That number only looks right because my fixture's other defect (601, below) leaves one appointment out. The set behind it is wrong.
- **`origin/master`:** `POST /appointment/search` with provA also returns 602. The other two endpoints had no provider filter on master.
- **How the data arises (reasoned, not driven):**
  - When a provider is removed, `AppointmentMapper.mapProvidersForAppointment` sets their row to CANCELLED and `voided=true`, which the filter handles.
  - `updateAppointmentProviderResponse` (`POST /appointment/{uuid}/providerResponse`) finds the provider without checking `voided` (`AppointmentsServiceImpl.findProviderInAppointment`, line 405) and overwrites the response. So if a removed provider later responds ACCEPTED or TENTATIVE, the row becomes voided with that response, and the filter counts it.
  - The module's own SQL views already treat voided rows as unassigned: `liquibase.xml` line 376 and others use `(pap.voided=0 OR pap.voided IS NULL)`.
- **Evidence:** `ProbeFilterIT` (DAO) and `ProbeControllerIT` (controllers). Logs are in `../log/probe-head.log` and `../log/probe-omod-head.log`.

## Defect 2: a provider row with a null response does not match `providerUuids`
`Restrictions.ne(response, CANCELLED)` becomes SQL `response <> 'CANCELLED'`, which is never true when `response` is NULL. The `response` column allows NULL (`liquibase.xml`, `response varchar(32) DEFAULT NULL`).

- **Data:** appointment 601 on 2098-03-10, with one provA row whose response is null and which is not voided.
- **Head:**
  - The DAO day list and summary with provA return `[602, 603, 604, 605]`, so 601 is missing.
  - `POST /appointment/search` with provA also drops 601.
- **`origin/master`:** search with provA includes 601 (`../log/probe-master.log`: `n=9 ids=[601, …]`).
- **Why it matters less:** on master, serialising a null-response provider through REST throws an NPE (`AppointmentProvider.getResponse()` is null, `../log/probe-omod-master.log`). Without a provider filter, head would hit the same NPE. So these rows already break the REST endpoints, and the rule violation shows up at the DAO level.

## Smaller finding: `withoutDates` search returns fewer results than the limit
`getAppointmentsWithoutDates` applies `setMaxResults` to the joined SQL rows, and only then does `DISTINCT_ROOT_ENTITY` remove duplicates in memory.

- **Data:** appointments 611, 612 and 613 have no dates and each has provA and provB with ACCEPTED.
- **Request:** `providerUuids=[provA, provB]`, `withoutDates=true`.

| limit | head | master |
|---|---|---|
| 2 | `[611]` | `[611, 611]` |
| 4 | `[611, 612]` | `[611, 611, 612, 612]` |
| none | 3 | 6 |

The expected result is `min(limit, 3)`. Master lists appointments twice; head removes the duplicates but returns a short page. In production the limit is `webservices.rest.maxResultsDefault`.

## What matched the rule (run)
- **Several providers on one appointment:** counted once in the day list, the summary and search. On master, search listed 406, 602 and 606 twice each.
- **Response values:** ACCEPTED, REJECTED, TENTATIVE and AWAITING all match. CANCELLED does not match, and that includes CANCELLED plus voided (606 under provA).
- **The same uuid given twice** for each of the three types: no change in the result.
- **All three filter types at once** (2099-06-15: service A, location A, provA and provB): returns `[401, 406]`, which is correct.
- **Search combining** provider uuids A, B and A again with service A, a patient and `status=Scheduled`: returns 8 distinct appointments, which is correct apart from Defect 2's 601. Master returned 12 rows with duplicates and included 405, which has a CANCELLED provider.
- **The provider filter does not trim the providers collection:** 406 still shows both providers.

## What I did not run
- I did not drive the path that produces Defect 1's data (remove a provider, then that provider responds through `/providerResponse`). I inserted the resulting row directly.
- Search with `serviceTypeUuids` or `priorities` combined with the new filters, and search with no filter fields at all.
- Day view and summary for appointments on a voided service type together with the new filters.
- The frontend's unencoded `+0300` date strings on `appointmentSummary`. This parsing is not part of this change and behaves the same on master.
- Locations: I only checked null location by reading the code (an inner join drops it).
- The full `mvn -o clean verify` suite on head.

## Files and folders I left in place
- **Head checkout (`work/`), untracked:**
  - `api/src/test/java/org/openmrs/module/appointments/probe/ProbeFilterIT.java`
  - `api/src/test/resources/probeFilterData.xml`
  - `omod/src/test/java/org/openmrs/module/appointments/probe/ProbeControllerIT.java`
  - `omod/src/test/resources/{probeFilterData,filteredAppointmentsTestData}.xml`
- **Master worktree:** `../master-wt` (from `origin/master`), with the same probes adapted.
- **Logs:** `../log/probe-head.log`, `../log/probe-master.log`, `../log/probe-omod-head.log`, `../log/probe-omod-master.log`.
- **Build outputs:** `target/` folders in both trees, plus `../m2`.

The head `api` run exited 1 only because the JaCoCo coverage check failed; the IT itself passed. Later runs used `-Djacoco.skip=true`.
