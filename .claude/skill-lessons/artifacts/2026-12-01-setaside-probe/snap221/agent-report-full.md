**Verdict:** a maintainer should not merge this as it stands. The new filters work: AND across filter types, OR within a type, providers with a CANCELLED response excluded, no duplicate appointments. But the calendar's month cell and day view still disagree on the same data, with or without filters. The description's claim that "Results stay within `forDate`'s day" is false for the request format the O3 frontend sends. And `POST /appointment/search` changes in two ways the description doesn't state.

**What I ran at head (e326f41):** a full `mvn -o clean verify` with JDK 17 ended in BUILD SUCCESS. Results for the requested classes:

| Class | Tests | Failures / errors |
|---|---|---|
| `AppointmentDaoImplIT` | 65 | 0 |
| `AppointmentsServiceImplTest` | 51 | 0 |
| `AppointmentControllerTest` | 14 | 0 |
| `AppointmentsControllerTest` | 14 | 0 |
| `AppointmentControllerIT` | 16 | 0 |
| `AppointmentsControllerIT` | 20 | 0 |

My first run used only that subset, and it failed only at the jacoco coverage gate, which a subset can't meet. Log: `../log/head-full.log`.

I then wrote probe ITs and ran them at head and on `origin/master` (worktree `../master-wt`). The server timezone during the runs was `Africa/Nairobi` (UTC+3). The endpoint probe loads the PR's `filteredAppointmentsTestData.xml` plus these edits:
- 404 set to Arrived
- 401 moved to 2099-06-15 01:00–01:30
- 408 moved to 2099-06-16 01:00–01:30

## Defects

**1. The day view covers the wrong 24 hours when the frontend sends its own date format.** This is in master too, but the PR rewrites the `AppointmentsController.getAllAppointments` call that does it.
- **Cause:** `DateUtil.convertToLocalDateFromUTC` parses with `yyyy-MM-dd'T'HH:mm:ss.SSS` in UTC and ignores the trailing text. So `forDate=2099-06-15T00:00:00.000+0300` becomes 00:00 UTC, which is 03:00 local, and the window runs to 03:00 the next day.
- **Request:** `GET /appointments?forDate=2099-06-15T00:00:00.000+0300`.
- **Head and master, identical output:** `size=7 [402,403,404,405,406,407,408]`.
  - It includes 408, which starts 2099-06-16 01:00.
  - It leaves out 401, which starts 2099-06-15 01:00.
- **Overnight case:** `GET /appointments?forDate=2099-07-10T00:00:00.000+0300&serviceUuids=svcA` returns 409, the overnight appointment. The PR's DAO test `dailyListShouldApplySameDayRuleWithAndWithoutFilters` says 409 must not appear, but that test passes local midnight directly and never goes through the controller.
- **Month view:** `startDate`/`endDate` have the same 3-hour shift, so the June request covers 06-01 03:00 to 07-01 02:59.
- **Unencoded `+` in the month request:** decoding it to a space doesn't cause an error. The response is identical either way, because the offset is ignored anyway.

**2. The month cell and the day view count different sets of appointments.** Same on master, but `SUMMARY_STATUSES` is a line this PR moves.
- **Status:** the summary counts only Requested, Completed, Scheduled, CheckedIn and Missed. The day view lists every status.
- **Probe, unfiltered (head = master):** the month cell for 2099-06-15 shows 5, while the day view for 2099-06-15 lists 7, including 404 (Arrived) and 407 (Cancelled).
- **Probe, filtered by provA (head):** the month cell shows 3 and the day view lists 2.
- **Overnight:** the summary counts an appointment by its start time alone, while the day view also needs `endDateTime` before the next midnight. With `serviceUuids=svcA`, the summary for 07-10 counts 2 (409 and 410). The PR's own DAO test shows the day rule drops 409.
- **Why it matters:** the O3 tickets say the counts must match what the views show.

**3. Unstated regression in `POST /appointment/search`: a provider whose `response` is NULL no longer matches.**
- **Cause:** `Restrictions.ne(providers.response, CANCELLED)` becomes SQL `<>`, which is false for NULL. The column is `response varchar(32) DEFAULT NULL` in `liquibase.xml`.
- **Probe:** set row pa401's response to NULL, then search with `providerUuids=[provA]`.
  - Head: 401 is not returned.
  - Master: 401 is returned.
- **Scope:** the REST mapper always sets a response, so only rows written outside it are affected. The same rule applies to the new calendar filters.

**4. `POST /appointment/search` with `withoutDates` and `providerUuids` returns fewer results than the limit, even when more appointments match.**
- **Cause:** `DISTINCT_ROOT_ENTITY` removes duplicates in memory, after SQL has already applied the `webservices.rest.maxResultsDefault` limit.
- **Probe:** three undated appointments (406 with provA and provB, plus 401 and 402), limit 2.
  - Head returns `[a406]`.
  - Master returns `[a406, a406]`.
  - 401 and 402 are never returned.
- **Description claim:** "each appointment once" holds, but the page is silently short.

## Test weaknesses
- **Vacuous test (reasoned from the code, not mutation-run):** `AppointmentControllerIT.shouldNotCountAppointmentsInSummaryWhenFilterUuidsAreUnknown` passes for `serviceUuids` whatever the DAO does. The controller narrows the service list to empty first, so `allMatch` runs over an empty list.
- **No positive-match endpoint test:** no omod IT checks that a filter which matches returns the right appointments.
- **Dataset can't be served over REST:** the PR's dataset has no `appointment_kind`. Served through REST it throws a NullPointerException at `AppointmentMapper.mapToDefaultResponse:271`; my probe hit this and had to set it.
- **Wrong dataset comment:** the dataset header says 408 has provA ACCEPTED, but no provider row exists for 408.
- **Overnight test proves the wrong thing:** the DAO overnight test checks a day rule that the endpoint doesn't follow on a server not running in UTC (see defect 1).

## Maintainability (not run)
- **Hidden coupling:** `addSearchCriteria` adds the `service` alias only when `applyServiceProviderLocationFilters` won't. If either side changes, the query either fails with a duplicate-alias error or loses the inner join that drops appointments without a service.
- **A fourth search still behaves the old way:** `POST /appointments/search` (plural) still uses `setProviderCriteria` (`AppointmentDaoImpl.java:270`). It matches CANCELLED providers and can return an appointment twice.

## What held
- **Unchanged without filters:** with no filters, `GET /appointments` and `appointmentSummary` give identical results at head and master.
- **Filters narrow as described:** on master the filter parameters are ignored (7 results); at head they narrow to 2.
- **Unknown UUIDs:** they return an empty result.
- **Refuted suspicion:** filtering by provider does not cut down the `providers` list in the response. Appointment 406 still lists both providers, in the DAO and in the JSON.

## Not run
- Mutation tests on the new tests.
- Daylight-saving days (the day window adds a fixed 24 hours).
- A server running in UTC.
- A real server or the frontends, including Bahmni's older UI.
- Repeated filter parameters at endpoint level (only the DAO tests use lists).
- `POST /appointments/search` (plural).
- Any performance measurement of the single summary query against master's one query per service.

## Artifacts I left in place
- **Worktree:** `../master-wt` (at `origin/master`, with the probe files copied in).
- **Probe files added to `work/`:**
  - `api/.../dao/impl/ProbePr221IT.java`
  - `omod/.../controller/ProbePr221EndpointsIT.java`
  - `omod/src/test/resources/probePr221Data.xml`
- **Logs** in `../log`:
  - `head-run1.log`
  - `head-full.log`
  - `head-probe*.log`
  - `master-probe.log`
- **Build output:** `target/` in both trees, plus the `../m2` and `../appdata` folders.
