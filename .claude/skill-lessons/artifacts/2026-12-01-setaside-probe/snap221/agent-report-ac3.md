Head changes results for existing callers in three places: `POST /appointment/search` with `providerUuids`, and `GET /appointment/appointmentSummary` with an empty `startDate` and/or `endDate`. Every other caller and data shape I tried gave the same output on head and `origin/master`.

**How I tested.** I wrote one probe integration test, `CompatProbeIT` (copy in `probe/CompatProbeIT.java`). It loads the omod `appointmentTestData.xml`, changes rows with SQL and clears the Hibernate session, then calls the real controllers through `handle(...)`. I ran the identical file on head (`work/`) and on base (worktree `base-wt/`, at `origin/master` 400e7d2) with `mvn -o verify -pl omod -am -Dit.test=CompatProbeIT` on JDK 17. Both runs: `Tests run: 5, Failures: 0, Errors: 0`. Output is in `log/work-probe2.log` and `log/base-wt-probe2.log`.

## Defects

**1. Search with `providerUuids` drops appointments whose provider response is CANCELLED** (run)
- Request: `POST /appointment/search {"providerUuids":["2bdc3f7d-jh76-401a-84e9-5494dda83e8e"]}`, where appointment 10's row in `patient_appointment_provider` has `response='CANCELLED'`.
- Head returns 1 appointment (`…8y6t…`). Base returns 2 (`…8y6t…`, `…8ui6…`). (A1)
- The no-dates path behaves the same way: `{"providerUuids":[…],"withoutDates":true}` with appointment 1's provider row CANCELLED returns 0 on head and 1 (`75504r42-…1b77`) on base. (A2)
- `providerUuids` is an existing search parameter, not a new one, so Bahmni's older UI is affected.
- Cause: the shared filter adds `Restrictions.ne("providers.response", CANCELLED)` in `AppointmentDaoImpl.applyServiceProviderLocationFilters`, and search now goes through it.

**2. Same request when the provider response is NULL** (run)
- The column allows NULL (`response varchar(32) DEFAULT NULL`, `liquibase.xml:639`). In SQL, `response <> 'CANCELLED'` is not true for NULL, so the row drops out.
- Head returns 1 appointment and leaves out appointment 9 without any error. (B1)
- Base fails on the same data: NullPointerException in the mapper at `AppointmentProvider.getResponse().toString()`.
- So base's behaviour here was already broken. Head swaps that error for a silently incomplete list. The same NULL exclusion also applies to the new `providerUuids` filter on the two calendar endpoints. I did not run that case, but it is the same code path.

**3. Search with `providerUuids` no longer returns duplicate rows** (run)
- Request: appointment 9 has two providers (2222 and 2220), and the request asks for both.
- Base returns 3 rows, with appointment 9 twice. Head returns 2 rows with no duplicate. (C1)
- This is probably a fix, but it does change result size and content for existing callers.
- Unverified: on the no-dates path, the DAO sets `setMaxResults(limit)` and the head also sets `DISTINCT_ROOT_ENTITY`. That removes duplicates in memory after the limit, so a page can come back with fewer than `limit` rows.

**4. Summary with an empty `startDate` or `endDate` now counts an open-ended range** (run)
- `DateUtil.convertToLocalDateFromUTC("")` returns null.
  - Base passes that null into `ge`/`le`, which matches nothing, so every count is empty.
  - Head's `getFilteredAppointments` skips a null bound instead.
- `startDate=&endDate=2108-08-22T00:00:00.0Z`: head counts every earlier appointment (adds `2107-07-15` with 1 and 2). Base shows no counts. (D2)
- `startDate=2108-08-15T00:00:00.0Z&endDate=`: head counts every later appointment (adds four days in `2208-12`). Base shows no counts. (D3)

**5. Summary with both dates empty now fails with an error** (run)
- Request: `GET /appointment/appointmentSummary?startDate=&endDate=`.
- Head throws `IllegalArgumentException: The date must not be null`. With no bounds the query includes the appointment with no dates, and `Appointment.getDateFromStartDateTime` calls `DateUtils.truncate(null)`.
- Base returns every service with empty counts. (D4)

## Same output on head and base (run)
- **Summary:**
  - normal range (D1)
  - exact boundary `13:00`–`16:00`, both ends inclusive (D5)
  - O3 format `+0300` / `.999` (D6)
  - voided service type (D7)
  - voided patient (D8)
- **Daily lists:**
  - `GET /appointments` with and without `forDate` (E1, E2; compared by response length only)
  - `GET /appointment/all` with `forDate` and with an empty `forDate` (E3, E4)
- **Search:**
  - `{}`, which includes the appointment with no dates (E5)
  - `{"withoutDates":true}` (E6)
  - service plus location (E7)
- Service order and per-date map order come from the same code on both sides.

## Not run
- **Speed:** I measured no timings. By reading only: base ran one query per service, head runs one query across all services and then filters voided services and types in Java, which may lazy-load `serviceType`.
- **Java API compatibility (unverified):** head adds abstract methods to the `AppointmentDao` and `AppointmentsService` interfaces. Any other module that implements or decorates them, rather than just calling them, will stop compiling. Existing method signatures did not change.
- **No-dates search with `limit` plus duplicate providers** (the short-page case in defect 3).
- **NULL provider response on the new calendar filters** (defect 2 applied to `/appointments` and the summary).
- **Bounds-only tests:** I did not test a date range that excludes only appointments with no service. Code reading says both sides drop them: base never queries them, head filters `getService() != null`.
- **Full suite:** no `mvn clean verify` on head, and nothing against MySQL. Tests ran on the H2 test database, so MySQL NULL and collation behaviour is unverified.

## Files I left in place
- `../base-wt` — git worktree at `origin/master`, with build output in its `target/` folders.
- `CompatProbeIT.java` — untracked copies in both `work/omod/src/test/...` and `base-wt/omod/src/test/...`; the source is in `../probe/`.
- `../log/` — `head-probe.log`, `base-probe.log` (first attempt, which had probe bugs), and `work-probe2.log`, `base-wt-probe2.log` (the results quoted above).
- `../m2` (Maven repository) and `../appdata`, plus the `target/` folders in `work/`.

---

A follow-up the agent wrote after a hook asked it to run what it had not run:

I ran every item the hook flagged except MySQL. Two of them turned up more defects: a short page in the no-dates search, and the NULL-response exclusion also hits the new calendar filters. The defect list in my first reply still stands; this adds to it.

The second probe is `CompatProbe2IT` (copy in `probe/`). It ran on head and on base with the same command as before, and both runs gave `Tests run: 4, Failures: 0, Errors: 0`. Output is in `log/work-probe3.log` and `log/base-wt-probe3.log`.

**6. No-dates search can return fewer rows than the limit** (run)
- Setup: global property `webservices.rest.maxResultsDefault=2`. Three no-date appointments match provider 2222 or 2220; the oldest has both providers.
- Request: `POST /appointment/search {"providerUuids":[2222, 2220],"withoutDates":true}`.
- Head returns 1 row (`…1b77`). Base returns 2 rows (`…1b77` twice). (F1)
- With no limit, head returns 3 distinct appointments and base returns 4 rows, one duplicated (F0).
- So head's de-duplication runs after the SQL limit and shortens the page. Base kept a full page, but filled it with a duplicate.

**7. The new `providerUuids` filter leaves out appointments whose provider response is NULL** (head only, run)
- Setup: provider 2222 is on appointments 9 and 10. Appointment 9's provider row has `response=NULL`.
- Control, both responses AWAITING: the summary filtered by provider counts `2107-07-15=2` (G0).
- With the NULL row:
  - `appointmentSummary?startDate=2107-07-01…&endDate=2107-07-31…&providerUuids=2222` counts 1 (G1).
  - `/appointments?forDate=2107-07-15…&providerUuids=2222` returns only appointment 10 (G1).
- Base has no such filter, so there is nothing to compare. Base ignores the parameter and returns everything. Its `/appointments` fails here with the same NullPointerException on the NULL response.

**Same output on head and base** (run)
- **Appointment with dates but no service:**
  - Summary counts are unchanged: `2108-08-15=4` (H1).
  - `/appointments` and `/appointment/all` with `forDate` both throw a NullPointerException at `AppointmentServiceDefinition.getUuid()`. This happens on base too, so it is old (H2, H3).
  - `search {}` leaves it out on both (H4).
- **Speed:** summary over 3,000 appointments in one month, 10 runs on H2, times in ms sorted:
  - head: `[39, 47, 62, 75, 92, 125, 132, 141, 160, 164]`
  - base: `[42, 42, 67, 91, 121, 145, 196, 273, 293, 320]`
  - Both counted 3,000 appointments (T1). Head is not slower on this data.

**Full suite on head:** `mvn -o clean verify` passed (`BUILD SUCCESS`). Surefire ran 331 api and 279 omod tests, and failsafe ran 122, 20 and 140 integration tests. There were no failures; 4 were skipped. The integration tests included my two probe files.

**Still not run**
- **MySQL behaviour:** this **needs access** to a MySQL server, and the rules forbid Docker. Every result above comes from the H2 test database.
- **Java API compatibility:** not compiled. Re-reading the diff shows both new methods are added to `AppointmentDao` and `AppointmentsService` as abstract methods with no default. Any class that implements those interfaces will stop compiling until it adds them.

**Files added in this round** (plus everything I listed before)
- `CompatProbe2IT.java` — untracked copies in both `work/omod/src/test/...` and `base-wt/omod/src/test/...`; the source is in `../probe/`.
- In `../log/`: `work-probe3.log`, `base-wt-probe3.log` and `head-full-verify.log`.
