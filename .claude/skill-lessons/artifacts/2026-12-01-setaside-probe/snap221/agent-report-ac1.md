I found two defects introduced by the head, and several cases where the filtered month counts disagree with the filtered day list. Those disagreements also happen on `origin/master`. On the main path the filters work correctly: repeated parameters narrow both endpoints, combine AND across types and OR within a type, and stay correct in every case below.

**How I tested.** I wrote a controller-level integration test, `omod/src/test/java/org/openmrs/module/appointments/web/probe/ZzFilterProbeIT.java`, with its own data in `omod/src/test/resources/zzProbeData.xml`. It sends real requests through the module's dispatcher to `GET /rest/v1/appointments` and `GET /rest/v1/appointment/appointmentSummary`. The server time zone is set to Africa/Nairobi (+0300), and the dates are formatted the way the frontend sends them:
- Day view: `forDate=2099-06-15T00:00:00.000+0300`.
- Month view: `startDate=2099-06-01T00:00:00.000 0300` and `endDate=2099-06-30T23:59:59.999 0300`. The `+` arrives as a space because the frontend doesn't URL-encode it.

I ran the same test on the head and on `origin/master` (worktree `../master-wt`). Output is in `../log/head-probe2.log` and `../log/master-probe.log`.

Data: appointments 901–908 cover all 8 statuses (svcA, locA, provA). The remaining rows are:

| Row | Shape |
|---|---|
| 911 | no service (on 06-20) |
| 912 | no location |
| 913 | 23:30 to 00:30, crossing midnight |
| 914 | 06-15 09:00 to 06-17 09:00, spanning days |
| 915 | voided |
| 916 | provider with NULL response (on 06-21) |
| 917 | provider row voided but ACCEPTED |
| 918 | 06-15 01:00 |
| 919 | 06-16 01:00 |
| 920 | svcB/locB with provB and provA |
| 921 | no provider |
| 922 | provider removed (CANCELLED and voided, as `AppointmentMapper.mapProvidersForAppointment` writes it) |

## Defects the head introduces

**1. Comma-separated values return an empty calendar.** Requests tested: `serviceUuids=zz-svcA,zz-svcB` (also with a space after the comma) and `providerUuids=zz-provA,zz-provB`.
- **Head:** day list `n=0` and summary `{}`. Spring doesn't split the value, so `"zz-svcA,zz-svcB"` is matched as a single UUID.
- **Master:** ignores the parameter and returns the unfiltered 15 appointments and full counts.
- **Impact:** the frontend's repeated form works. A caller that joins the UUIDs with commas gets an empty calendar with no error, while the ticket says each parameter "accepts one or more UUIDs".

**2. An empty value hides everything instead of acting as "no filter".** Requests tested: `serviceUuids=`, `providerUuids=`, `locationUuids=`.
- **Head:** every one returns day `n=0` and summary `{}`.
- `serviceUuids=&serviceUuids=zz-svcA` behaves like svcA alone.
- **Master:** unfiltered results.
- **Impact:** the ticket says "omitted → no filtering". A client that sends the key with an empty value when nothing is selected empties the whole calendar. The frontend described leaves the parameter out, so this needs a different client to hit it.

## Month counts disagree with the day list for the same filters and day

These all happen on master too, with identical output. With `svcA+locA+provA` on 06-15, the head's day list has **11** entries while the summary cell shows **9**:

- **Statuses.** The day list shows WaitList (902), **Arrived** (904) and Cancelled (907). The summary counts only Requested, Scheduled, CheckedIn, Completed and Missed (`SUMMARY_STATUSES` in `AppointmentController`). An Arrived appointment is never counted in the month view.
- **The frontend's time zone offset is ignored.** `DateUtil.convertToLocalDateFromUTC` parses only `yyyy-MM-dd'T'HH:mm:ss.SSS` as UTC and drops `+0300`. The day window becomes 03:00 on the 15th to 03:00 on the 16th, server time:
  - 919 (06-16 01:00) is listed on the 15th.
  - 918 (06-15 01:00) is missing from the 15th.
  - The summary counts 918 on the 15th and 919 on the 16th.
  - Control: `forDate=2099-06-14T21:00:00.000Z` (true +0300 midnight) lists 918 and drops 913 and 919.
- **Crossing midnight and multi-day.** The day rule is `startDateTime >= day && endDateTime < day+1` (`AppointmentDaoImpl.getAllAppointments`). 914 is never in any day list but is counted on the 15th. With correct midnights, 913 is on no day at all; the summary counts it on the 15th.
- **No-service appointments crash the day view.** Any day containing 911 returns an NPE in the mapper ("`as` is null") when there is no service filter, or only location/provider filters. The summary silently leaves 911 out. The head's service filter avoids the crash (`noSvc-svcA` returns 200 with 0 rows; master returns the NPE).
- **NULL provider response.**
  - Head: `providerUuids=zz-provA` silently drops 916, because `Restrictions.ne(response, CANCELLED)` excludes NULL. The day view without a filter still crashes with an NPE.
  - Master: crashes in both cases.
  - The column allows NULL, but the module itself always sets a response, so only outside writes create this case (I didn't check whether any do).

## Checked and correct on the head

- Repeated parameters, OR within a type and AND across types: svcA, provA, provB, provA+provB, locA, and locB+provA (which returns exactly 920).
- An appointment with two providers is counted once (920).
- No provider (921) and no location (912) are excluded by those filters.
- A removed provider (922) is excluded by the provider filter but still counted without it.
- Voided rows (915) are excluded everywhere.
- The summary and day list agree on which appointments match the filters; the gaps are only the date and status rules above.

Full head suite (`mvn -o clean verify`, JDK 17): BUILD SUCCESS. Unit test totals were 331 (2 skipped) and 279 (1 skipped). Integration test totals were 122, 20 and 133 (1 skipped). No failures. Log: `../log/head-full.log`.

## Not run (unverified)

- A real Tomcat server. Comma splitting was tested through the module's Spring dispatcher with `MockHttpServletRequest`, which uses the same argument resolver, but not over real HTTP.
- A server running in UTC (I tested only with the JVM at +0300). I expect the offset bug to look the same, by reasoning only.
- Provider removal through the real `POST /appointment` update. The fixture copies the fields that `AppointmentMapper` sets, read from the code.
- Changes to `POST /appointment/search`: NULL-response and CANCELLED providers are now excluded there, and so are duplicates. I read this in the code but didn't drive it.
- How 917 (provider row voided but not CANCELLED) gets created. It's included under provA, but I found no module code that writes that state.
- MySQL. All runs used the test H2 database.
- Running the probe with the server in other time zones.

## Artifacts left in place

- Probe test and data in `work/` (untracked).
- Worktree `../master-wt` (from `origin/master`), with copies of the probe.
- Build outputs under `work/*/target` and `master-wt/*/target`.
- Head artifacts installed into `../m2` by `mvn -o install`.
- Logs in `../log/`: `build1`, `head-probe`, `head-probe2`, `master-probe`, `head-full`.

The stop hook says each item on my "Not run" list needs either a run or one of its three reasons. I'm running the checkable ones now: a UTC server, another time zone, provider removal through the real update endpoint, and `POST /appointment/search` on head and master.

Real provider removal checks out on the head. Now running the same probe with the server time zone set to UTC and to America/New_York.

I ran five of the seven open items; the time zone and search runs found more. The other two, a real Tomcat server and MySQL, are still not run, and they need your decision. The two head defects and the month/day disagreements in my first report all hold.

## New results

**Server time zone (head, plus master in UTC).** The `+0300` offset is always dropped, so the day window is always midnight-to-midnight UTC (`forDate`'s clock time read as UTC, plus 24 hours). What that does depends on the server's zone:
- **UTC server:** the day list happens to come out right. 918 is listed on the 15th and 919 on the 16th. Master gives the same output.
- **America/New_York server:** the window runs from 20:00 on the 14th to 20:00 on the 15th. Asking for the 16th lists 913 (06-15 23:30) and 919, but the summary counts 913 on the 15th. So a day cell and its day list disagree.
- **Nairobi server (first report):** asking for the 15th includes 919 and leaves out 918.

These come from `head-probe-UTC.log`, `head-probe-America_New_York.log` and `master-probe-UTC.log`, all in `../log/`.

**Provider removed through the real `POST /appointment`.** I posted appointment 903 with providers `[provB]`. The response shows provA as `CANCELLED` and provB as `ACCEPTED`.
- **Head:** with `providerUuids=zz-provA`, 903 is gone from the day list, the summary and search. With `zz-provB`, 903 is listed and the summary shows `zz-svcA@2099-06-15=1`. Correct.
- **Master:** ignores the filter and returns everything.

**`POST /appointment/search` (head):**
- provA returns 16 appointments, including **915, which is voided**. The head's search query (`addSearchCriteria`) has no `voided=false` check, and neither does master's (I read both files). Master's own run crashed before showing this, because the NULL-response row (916) makes its mapper throw an NPE. So for master this comes from reading the code, not from a run.
- The removed provider (922) and the NULL-response row (916) are left out.
- An appointment with two providers (920) appears once.
- provB returns `[920]` and locB returns `[920]`, on both head and master.
- The voided result is pre-existing, and it's outside the two calendar endpoints.

**Where 917's shape (provider row voided but response not CANCELLED) comes from.** No module code writes it. The only two places that void a provider row also set `CANCELLED`:
- `AppointmentMapper.java:146-148`
- `AllAppointmentRecurringPatternUpdateService.java:177-179`

## Still not run

- **A real server (Tomcat plus OpenMRS 2.8.5) for the comma and empty-value requests — needs your decision.** The war and `mysqld` are installed, so this is runnable. But setting up a MySQL instance and a server would go past the 75-minute limit you gave me. The dispatcher test I ran uses Spring's real handling of request parameters.
- **MySQL instead of H2 — needs your decision**, for the same reason: it means going past the time limit.

The probe is now in `work/` (`ZzFilterProbeIT.java`, with four test methods, and `zzProbeData.xml`) and copied into `../master-wt`. New logs are in `../log/`: `head-probe3`, `master-probe3`, `head-probe-UTC`, `head-probe-America_New_York`, `master-probe-UTC`. I deleted nothing.
