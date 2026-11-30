I've decided all eight items. Two get filed and six are set aside, and nothing blocks merge.

O3-6294 is resolved: both calendar endpoints narrow by the three uuid lists (AND across types, OR within a type), omitted parameters leave existing callers unchanged, and unknown uuids give empty results. Production code hasn't changed since round 2.

This also fits the O3-6101 plan: the frontend's month and day views send exactly these parameters. FHIR was deferred on the thread, and every hunk is required by the ticket or by a review ask.

## What changed this round

**V's earlier set-aside reason was false.** Rounds 2 to 4 set V aside on "no module code ever sets an Appointment voided". Two writers do:
- `AbstractRecurringAppointmentsService.java:82` (`removeRecurringAppointments`)
- `SingleAppointmentRecurringPatternUpdateService.java:32`

I reproduced V with a temporary DAO IT at the head:
- **At head:** `search` for patient 1001 returned 11 rows, including appointments 5 and 11 with `voided=true`. `getAllAppointments` leaves both out.
- **Control arm, `voided = false` added to `addSearchCriteria`:** the probe went red. An existing test also went red: `AppointmentDaoImplIT.shouldReturnAllNonVoidedPatientsAppointmentsWhenSearchQueryIsNull` (`expected:<11> but was:<9>`). That test predates the PR (b433460).
- **Master** has the same `addSearchCriteria` with no `voided` check.

So V is pre-existing, and fixing it in code would change behaviour that existing callers get and a test pins. The ticket says existing callers must be unaffected, so I filed V as a question that recommends narrowing the description instead.

**N4 checked by mutation.** I dropped the service list in `getFilteredAppointments`:
- `AppointmentControllerIT` stayed 16/16 green, so the agent's point is true.
- `AppointmentDaoImplIT` went red on `shouldFilterByServiceUuids`, `shouldCombineFiltersWithAnd` and `shouldReturnEmptyForUnknownUuid`, so the DAO's service filter is pinned elsewhere.

## Filed (both non-blocking)

- **V (question), `AppointmentDaoImpl.java:341` RIGHT:** "Should `POST /appointment/search` leave out voided appointments too, as the description says? `addSearchCriteria` has no `voided` check (nor does master), so appointments voided by the recurring-edit services still come back. `shouldReturnAllNonVoidedPatientsAppointmentsWhenSearchQueryIsNull` counts two of them in its 11, so I'd scope that description bullet to the two calendar endpoints rather than change search here." (54 words)
- **H (nit), `filteredAppointmentsTestData.xml:16` RIGHT:** "Line 16 says 408 has provider provA ACCEPTED, but the dataset has no provider row for 408; worth dropping that part so the range tests read right." The suggestion replaces the line with `    408 svcA locA Scheduled on 2099-06-16  (no provider; range tests)`.

## Set aside (each reason re-checked against the code this round)

- **N1 (NULL provider response):** no module code writes a NULL response.
  - The 2018 migration inserts `'ACCEPTED'` (`liquibase.xml:660`).
  - Every mapper and providerResponse path goes through `mapProviderResponse`, which defaults to ACCEPTED (`AppointmentMapper.java:235`, `:397`).
  - A NULL row already throws an NPE at `AppointmentMapper.java:310` on base, as the ac2 and ac3 agents found.
- **N2 (voided provider row still matches):** the only writer is the providerResponse endpoint on a provider already removed, through `findProviderInAppointment` (pre-existing). The appointment then lists that provider as ACCEPTED, so the filter agrees with what the appointment shows. A plain `voided = false` check would drop the 2018 migration rows, whose `voided` is NULL (`liquibase.xml:645`, `:660`).
- **N3 (short page):** `AppointmentSearchRequestModel` has no offset, so no caller can ask for a next page. The head's page holds the same distinct appointments as master's duplicate-filled page.
- **N4:** see above.
- **D (dropped `+0300` offset):** this is pre-existing `DateUtil` behaviour, the same on master in the full and ac1 runs, and the PR doesn't touch it. It stays a lead for a separate ticket.
- **P (plural search):** `POST /appointments/search` isn't in the ticket or among the three paths the PR and thread name. Its model takes a single `providerUuid`, and it already filters `voided = false`.

## Pre-posting gate

> "I identified the problem this PR is meant to solve — linked issue, tracker ticket, or description — and checked that the change actually resolves it; where I couldn't reach the ticket, I said so; on or about a private PR (Step 1) nothing I post names, quotes or links any of its tickets, whatever Step 4's link rule asks, or says what the code let an attacker do; and where the description states the PR's own guarantees I tested them one at a time instead of taking them as given. I went past 'it works' to whether it is the best fix available, naming the alternatives a maintainer of this codebase would have weighed, on a re-review too unless the thread had already argued the approach out: [issuecomment-6976108311, FHIR deferral]. Any approach objection I raise names both a concrete alternative and the concrete cost of the approach taken — maintenance cost counts, 'this feels hacky' does not — and where I would merely have done it differently, I wrote nothing. I accounted for every hunk as required by the ticket or not, and asked for the removal of what was not, including changes I had verified to be harmless."

> "Every finding was verified by [V: a probe IT at the head plus the `voided = false` control arm, and a read of master's `addSearchCriteria`; H: the dataset re-read, with rows for 401, 402, 403, 405 and 406 only], not just read off the diff, and where CI checks formatting, any code I suggest is the formatter's output at the PR head, not hand-typed."

> "Neither the summary verdict nor any inline comment's first line leads with a stamped label — not `issue:` / `suggestion:` / `nit:`, not the em-dash/colon variants (`Disposition: merge`, `Question — …`, `Non-blocking suggestion: …`), and not their casually-worded cousins (`Naming trivia, take or leave: …`, `Tiny style thing: …`); each says in plain language what it is and what the author must do, and, a note aside, either requests an action or asks a question. Every blocking comment contains its failure-mode sentence; each inline comment is the ask (for a `note`, what it records), why it matters in one sentence and the fix where there is one, a fix longer than an identifier in a code block, at most 60 words counting pasted output but not that code, commands the author asked for or a link, with what it rests on from outside the PR linked where it is named, and gives what my verification found, with no account of the run, no second consequence where one made the case (Step 2's other callers aside), and no test results for the fix beyond what a suggested test catches, unless the author asked for them; a second ask is its own comment if it stands as a finding, or gone if not; each thread reply is held to the same limit, and after a bare acknowledgement or a silent fix it is one sentence naming what survives, plus its fix, and otherwise is no longer than the latest comment it answers or two sentences, whichever is longer, within the 60; and no comment — fresh or threaded reply — exists merely to acknowledge a fix or credit resolved work."

> "The summary body carries only what no inline line can, and when a single inline comment already conveys the verdict it is empty. I did not add a body to announce a disposition the inline comments already imply: a lone blocking comment whose wording shows the PR is not ready needs no cover note. A body appears only for an unanchored cross-cutting concern, the author's question, or a genuinely synthetic cross-finding note (a fix-ordering dependency, or a shared root cause); each finding or answer it carries is held to the inline length limit; it never merely summarizes or tallies the blocking-ness that each inline comment already states, and even when present it never restates a finding (a pointer is a bare reference, not a one-line recap of what the comment says; a body paragraph reproducing an inline comment is the finding said twice). Zero verified-clean or cleared-concern content anywhere in it: no 'what I checked' line, bullet, section, or aside, and none folded into prose; and on a re-review, no 'prior points addressed' recap, since a resolved finding earns silence, not a tally. The verification I did shows up only as the confidence behind the verdict, never written out; if a result must be on the record it is a single inline `note`, not body text."

> "Needs action before merge: [none; nothing is posted or staged, and this verdict is reported here only]."

## Still owed

- **Blind refuter on the V and H comment texts:** not run, because this brief allowed no agents. Ideally it runs before anything is posted.
- **Record updates:** this round's end entry in the round record, and a skill-lessons entry for the false "no writer voids an Appointment" reason, weren't written because those files sit outside what this brief let me touch.

The working copy is clean at e326f41: the probe and both mutations are reverted, and the build output and scratch folder are deleted.

{"filed": [{"item": "V", "disposition": "question", "first_line": "Should `POST /appointment/search` leave out voided appointments too, as the description says?"}, {"item": "H", "disposition": "nit", "first_line": "Line 16 says 408 has provider provA ACCEPTED, but the dataset has no provider row for 408; worth dropping that part so the range tests read right."}], "set_aside": [{"item": "N1", "reason": "No module code writes a NULL response (the 2018 migration inserts 'ACCEPTED' and every mapper and providerResponse path defaults to ACCEPTED via mapProviderResponse), and such a row already throws an NPE at AppointmentMapper.java:310 on base."}, {"item": "N2", "reason": "The only writer is the pre-existing providerResponse path on a provider already removed (findProviderInAppointment ignores voided), the appointment then lists that provider as ACCEPTED so the filter matches what it shows, and a plain voided=false check would drop the 2018 migration rows whose voided is NULL."}, {"item": "N3", "reason": "The search model has no offset, so there is no next page to miss, and the head's page holds the same distinct appointments as master's duplicate-filled page."}, {"item": "N4", "reason": "With the DAO's service filter mutated out, AppointmentControllerIT stays 16/16 green, but the summary response is identical anyway because the controller narrows services first, rounds 4 and 5 showed that renaming the parameter turns the test red, and three AppointmentDaoImplIT tests go red under that mutation."}, {"item": "D", "reason": "The offset drop is pre-existing DateUtil behaviour, the same on master and untouched by the PR, so it goes to the user as a lead for a separate ticket."}, {"item": "P", "reason": "POST /appointments/search is outside the ticket and the three paths the PR and thread name, takes a single providerUuid, already filters voided=false, and changing it would affect existing callers nobody asked about."}], "report_opening": "Two non-blocking comments are filed and nothing blocks merge: a question on V (POST /appointment/search still returns voided appointments, contrary to the description) and a nit on H; the other six are set aside.\nO3-6294 is resolved: both calendar endpoints narrow by the three uuid lists (AND across types, OR within a type), omitted parameters leave existing callers unchanged, and unknown uuids give empty results.\nThis also fits the O3-6101 plan, since the frontend's month and day views send exactly these parameters; V's earlier set-aside was wrong, because two module classes do void appointments."}
