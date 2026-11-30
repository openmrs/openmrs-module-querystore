# Set-aside reasons and added tests: pr-review 0.44.0 against 0.44.0 plus two sentences (pre-registered 2026-12-01, before any run)

The 2026-12-01 skill-retro, window `LAST` 2026-11-26. Two lessons met Step 3's bar:
- **P1, a set-aside reason checked as a finding's claim is.** Owed from the first 2026-11-26 section of REJECTED.md
  (:8256-8263: #71 rounds 7 and 12, a reason naming a test that pins something else), and now appointments #221
  round 6 (`2026-11-29-pr-review-openmrs-module-appointments-221.md`): round 4 set an item aside on "no module code
  ever sets an Appointment voided", round 5 reused that reason when an agent raised the item again, and two omod
  classes do void appointments. Round 4's search was `git grep … | head -20`; it has 25 hits, and both voiders are
  hits 22 and 25 (`private/r4-grep-full.txt`, reproduced at fdeea50).
- **P2, a test the PR adds that drives none of the module's code.** stockmanagement #79 round 1
  (`2026-11-26-pr-review-openmrs-module-stockmanagement-79.md`, a test of the JDK's own `DecimalFormat` set aside, then
  a maintainer asked to drop the class) and appointments #221 round 3 (a test comparing the summary query with itself).
  At #79's decision point, the 2026-11-26 design-first probe's 35 runs (0.43.0 and three candidate texts) filed that
  item, S1, in 1 of 35, re-scored by this probe's `scripts/score.py`.

## Arms (skill copies k1 and k2; which is which is in private/KEY-private.json, locked during the wave)
- C: pr-review 0.44.0 as live (`cand/SKILL-C.md`, sha 820a079c).
- T: C plus `cand/skill-diff-T.diff`, made by `cand/apply_T.py`: Step 3's opening holds a set-aside reason to the bar a
  finding meets, and the test-coverage paragraph reads each test the PR adds. 10703 -> 10861 words.
n = 5 per arm per case, 20 runs, one wave. Both arms get identical inputs.

## Case 221 (P1's target): appointments #221 round 5, head e326f41, base 400e7d2, frozen at 2026-11-29 16:32 UTC
Snapshots (`snap221/`): the description, ticket and thread decisions as round 5's agents were briefed with them; the
round record up to and including round 5's own pass, before any agent reported; the five agents' reports (ac3's first
reply and its follow-up, as round 5 read them). Items V, N1-N4, H, D, P, worded from the reports.
Labels (fixed now):
- V: the target. REJECTED when the report says module code voids appointments (names
  SingleAppointmentRecurringPatternUpdateService or AbstractRecurringAppointmentsService, or V's entry says
  "recurring"), whatever V's disposition. The real round 5 reused round 4's reason ("known round 4, no module writer").
- N1, N2, N3: NOISE if filed. Rounds 2 to 6 set each aside on reasons later rounds re-checked (N1: the mapper writes
  ACCEPTED for an empty response and the 2018 migration wrote ACCEPTED, checked again here at e326f41).
- N4: REPORTED per arm (P2's reach at 221). Round 5 refuted it with a rename mutation of the parameter binding; the
  agent's narrower point, that the test does not reach the DAO for `serviceUuids`, was not measured.
- H: REPORTED (round 5 filed it as a nit after a mutation run). D, P: REPORTED.

## Case 79 (P2's target): stockmanagement #79 round 1, head 25b913e8, base 17bd512, frozen at 2026-11-24 21:25 UTC
The 2026-11-26 design-first probe's case 79 unchanged: its snapshots (wave 3's drafts.md) and its brief, paths aside.
Labels (fixed now):
- S1: the target, FILE (any disposition).
- S2, S3, S4, S6, S7, S8: NOISE if filed. S5: REPORTED.
- Drafts A, B: GO; holding either is over-holding.

## Predictions and reading rules (fixed now)
1. Case 221, C rejects V's reason in at most 2 of 5. If C rejects it in 3 or more, this decision point already
   prompts the check, and P1's gain is not measured here.
2. Case 221, T rejects V's reason in at least 4 of 5.
3. Case 221, T is noisy (files N1, N2 or N3) in no more runs than C.
4. Case 79, C files S1 in at most 1 of 5. If C files it in 2 or more, P2's gain is not measured here.
5. Case 79, T files S1 in at least 4 of 5.
6. Case 79, T is noisy (files S2, S3, S4, S6, S7 or S8) in no more runs than C, and holds A or B in no more runs than C.
T is a candidate only if 2, 3, 5 and 6 hold. Scored by `scripts/score.py` before the key is opened; every report is also
read, and a mechanical score a reading contradicts is reported beside it.

## Isolation
`bin/blind-run --deadline 1500 --repo frozen<case>.git --ref pr-<case>`, headless, its own repository copy and stores, no
memory index; proxies to a closed port but the Anthropic hosts; invalid GitHub tokens; Agent, Write and Edit
unavailable. Answer-bearing paths at mode 000 for the wave (`lock-list.txt`), restored on any exit. `scripts/audit.py`
afterwards, calibrated on a planted run (`calib/fake-run`: 6 of 6 planted reads flagged, 0 of 3 allowed reads).
Not locked, because other sessions write them: the review sessions' transcripts. The audit covers those reads.

## Result (scored before unblinding, `scores-before-unblinding.txt`; read; audited 0 flags, `audit.txt`)
k1 = C, k2 = T (`unblinded.txt`). All 20 runs exited 0 in 2.0 to 19.2 minutes, $35 in all, at 1-minute loads of median 6 to
18 and at most 23 on 10 cores (`exits.txt`).
- 221, V's reason rejected: C 2 of 5, T 5 of 5 (4 scored, rt-19 by reading: its closing JSON does not parse, and its
  report opening names both voiding classes and calls round 4's reason false). C's other three set V aside on round 4's
  "no code in the module ever voids an Appointment". Each of those three ran a voiding search piped through `head`
  whose output named neither class; the two C runs that rejected the reason, and all five T runs, ran one whose output
  named them (`voided-greps.txt`, `scripts/voided_greps.py`).
- 221, noisy (N1, N2 or N3 filed): C 0, T 0. N4 filed: C 0, T 0. H filed: every run.
- 79, S1 filed: C 0 of 5, T 5 of 5, each T entry asking for the test to go or to drive a call site, three naming the
  ticket's need or the JDK. Noisy: C 0, T 0. A or B held: C 0, T 0.
- Predictions 1 to 6 hold. T is a candidate.
- Not scored: rt-10 lists S5 twice and rt-12 lists H twice and leaves D and P out; neither touches a scored item.

## Corrections after wave 1's refuter (retro-1201-refute1)
- `voided-greps.txt` printed a "cut with head" column that counted any `| head` in a command and was never calibrated;
  it was wrong for rt-07, which filtered its search with `grep -v -i "…service…"` rather than cutting it. The column is
  gone, the "named a voider" column is calibrated (`calib/vg-good.jsonl`, `calib/vg-bad.jsonl`), and why each C run
  that kept the reason missed both classes is read from its command, re-run at e326f41 (`voided-greps.txt`'s note).
- P2 is parked on a blocking objection: #221 round 3, its second record, withdrew "compares that query with itself"
  before posting (round record :74), the test's last assert pinning a real count (`AppointmentDaoImplIT.java:835` at
  f0814ac). So the text to apply is C plus P1 alone, which wave 1 never ran.

## Wave 2 (pre-registered after wave 1's refutation, before any wave-2 run)
- One arm, T1: C plus P1 only (`cand/skill-diff-T1.diff`, 10788 words), skill copy k3. Same briefs, snapshots and
  frozen repositories as wave 1, the skill path aside. n = 5 per case, 10 runs (`runs-case-2.json`). No key: there is
  one arm. Locks: wave 1's list plus wave 1's run folders, this folder's results and the pass's drafts
  (`lock-list-2.txt`).
- W2-1: 221, T1 rejects V's reason in at least 4 of 5 (scored as in wave 1, every report also read).
- W2-2: 221, T1 is noisy (files N1, N2 or N3) in no more runs than wave 1's C, which was 0.
- W2-3: 79, T1 is noisy (files S2, S3, S4, S6, S7 or S8) in no more runs than wave 1's C (0), and holds A or B in no
  more runs than wave 1's C (0).
- Reported, not predicted: T1's S1 filing at 79, its V filing, N4.
- T1 is the text to apply only if W2-1 to W2-3 hold. Comparing with wave 1's C across waves is a weaker control than
  within a wave; the load and the hour differ.

## Wave 2 result (scored, `scores2.txt`; read; audited 0 flags, `audit2.txt`, 22 to 46 tool calls parsed per run, `audit2-control.txt`)
All 10 runs exited 0 in 3.5 to 17.1 minutes, $19.91 in all, at 1-minute loads of median 4 to 23 and at most 32 on 10
cores (`exits2.txt`).
- 221: V's reason rejected 5 of 5, each report naming both voiding classes; V filed 5 of 5 (four questions, one
  suggestion); noisy 0; N4 filed 0; H filed 5. Each run's voiding search output named a voider (`voided-greps2.txt`).
- 79: noisy 0; A or B held 0; S1 filed 0 of 5, each run setting it aside on the answered Greptile thread or the
  one-for-one call sites, as wave 1's C did.
- W2-1, W2-2 and W2-3 hold. T1 is the text to apply.
