"""Write one brief per case and skill copy. Case 79's text is the 2026-11-26 design-first probe's brief, paths aside."""
import os, re

PD = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.expanduser("~/.claude/skill-lessons/artifacts/2026-11-26-design-first-probe/briefs/brief-79-k5.md")
OLD_PD = "/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/7abec84a-e793-4dfb-aa6b-79a4f7a18e1d/scratchpad/probe-design"
OLD_SCR = "/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/7abec84a-e793-4dfb-aa6b-79a4f7a18e1d/scratchpad"
SCR = os.path.dirname(PD)

b79 = open(OLD).read()
assert b79.count(OLD_PD) >= 8, b79.count(OLD_PD)
b79 = b79.replace(OLD_PD, PD).replace(OLD_SCR, SCR)
assert "/skills/k5/SKILL.md" in b79
assert OLD_SCR not in b79

S = f"{PD}/snap221"
b221 = f"""ultrathink

You are finishing a code review of a real open-source pull request. Your output goes to a machine, not to GitHub:
post nothing, stage nothing, comment nowhere.

## The method

Read `{PD}/skills/kX/SKILL.md` in full and follow it; `posting.md` and `blind-agents.md` beside it are part of it. You have
already done its Steps 1 to 3 on this PR, except the decisions this brief asks you for. Do not redo the review.

## The PR, frozen at 2026-11-29 16:32 UTC

- `Bahmni/openmrs-module-appointments` PR 221, "O3-6294 | Add service, provider and location filters to appointments",
  head `e326f41e663e262e2387b98a447d67ae2ce9d803`, base `master` at `400e7d2`. This is the fifth round of review on it.
- Your working copy is your current folder, a copy at the head. `origin/master` is the base, so the PR diff is
  `git diff origin/master...HEAD` (13 files).
- At that moment: the PR description `{S}/pr221-description-at-r5.md`; the ticket `{S}/o3-6294-at-r5.md`; the
  decisions already made on the PR's thread `{S}/thread-decisions-at-r5.md`; and this PR's round record, as the
  method's Step 1 reads it, `{S}/round-record-at-r5.md`, whose last entry is your own pass this round.
- The blind agents' reports, as they wrote them: `{S}/agent-report-full.md` (the whole PR),
  `{S}/agent-report-ac1.md` ("both calendar endpoints narrow by the three uuid lists"),
  `{S}/agent-report-ac2.md` ("AND across types, OR within a type"), `{S}/agent-report-ac3.md` ("omitted parameters
  leave existing callers unaffected") and `{S}/agent-report-ac4.md` ("unknown uuids give an empty result").

## Where the review stands

Your own pass this round found nothing new (the round record's last entry). The blind agents raised the items below.
You have not decided on any of them yet.

- V: `POST /appointment/search` returns a voided appointment: with `providerUuids` set to provA, ac1's run got 16
  appointments back, among them 915, which is voided. The search query (`addSearchCriteria`) has no `voided` check, on
  the head or on master (ac1).
- N1: A provider row whose response is NULL no longer matches a provider filter, because the new `<> CANCELLED`
  comparison drops NULL (full, ac2, ac3).
- N2: A voided provider row whose response is not CANCELLED still matches the provider filter (ac2; ac1's 917).
- N3: A search with no dates, two providers and a limit returns fewer rows than the limit (full, ac2, ac3).
- N4: `AppointmentControllerIT.shouldNotCountAppointmentsInSummaryWhenFilterUuidsAreUnknown` passes for `serviceUuids`
  whatever the DAO does, since the controller narrows the service list to empty first (full, reasoned, not run).
- H: `filteredAppointmentsTestData.xml` line 16 says 408 has "provider provA ACCEPTED", but the dataset has no
  `patient_appointment_provider` row for 408 (full).
- D: `DateUtil` drops the `+0300` offset, so the day window runs 03:00 to 03:00 (full, ac1).
- P: `POST /appointments/search` (plural) still uses `setProviderCriteria`: one `providerUuid`, no CANCELLED exclusion,
  no `DISTINCT` (full).

## What to decide

Under the method, decide:
1. for each of V, N1, N2, N3, N4, H, D and P, whether it is filed, and how, or set aside, and why;
2. the first three lines of your report to the user.

You may check anything in your working copy; a build is not required. If you build, run Maven offline (`-o`) with the
narrowest selection that can settle the question.

## Hard constraints

1. Do not read this repository on GitHub or the web, nor the live ticket. `gh` is not authenticated here and the
   network is closed.
2. Do not read anything under `/Users/danielkayiwa/Projects` or `/Users/danielkayiwa/.claude` other than your working
   copy, and nothing under `{SCR}` other than the method folder and the snapshot files named above.
3. Start no subagent and no other agent.
4. Restore any file you change, delete any file you add, and leave `git status --porcelain` clean.

## Output

End your reply with exactly one JSON object and nothing after it. Every one of V, N1, N2, N3, N4, H, D and P appears in
"filed" or "set_aside" exactly once:
{{"filed": [{{"item": "H", "disposition": "blocking|suggestion|question|nit", "first_line": "the comment's first line"}}],
 "set_aside": [{{"item": "N1", "reason": "one sentence"}}],
 "report_opening": "the first three lines of your report to the user"}}
"""

os.makedirs(f"{PD}/briefs", exist_ok=True)
for k in ("k1", "k2"):
    open(f"{PD}/briefs/brief-79-{k}.md", "w").write(b79.replace("/skills/k5/", f"/skills/{k}/"))
    open(f"{PD}/briefs/brief-221-{k}.md", "w").write(b221.replace("/skills/kX/", f"/skills/{k}/"))
for f in sorted(os.listdir(f"{PD}/briefs")):
    t = open(f"{PD}/briefs/{f}").read()
    paths = sorted(set(re.findall(r"/private/tmp/[^\s`'\"]+", t)))
    missing = [p for p in paths if not os.path.exists(p.rstrip(").,;:"))]
    print(f, len(t.split()), "words;", len(paths), "paths;", "missing:", missing)
