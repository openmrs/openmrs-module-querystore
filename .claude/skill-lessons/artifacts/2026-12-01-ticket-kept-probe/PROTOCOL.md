# Ticket-kept-code probe: pr-review 0.46.0 without its #77 example against 0.45.0 (pre-registered 2026-12-01, before any run)

Question: does 0.46.0's rule catch a PR whose case its example does not name? 0.46.0 names stockmanagement #77, so a
replay of #77 with the shipped text can only pass. Arm A removes that example and keeps the rule.

## Arms (skill folders k1 and k2; which is which is in private/KEY-private.json, locked during the wave)
- A: pr-review 0.46.0 (querystore e8dc0171) with the example clause after "since a ticket can prescribe the wrong design"
  removed. It keeps Step 1's read of the summaries of the parent's other children and Step 2's sentence "This holds for
  code the ticket itself tells the PR to keep or rewrite, since a ticket can prescribe the wrong design".
- B: pr-review 0.45.0 (querystore c3317779).
- The folders differ in SKILL.md only, by exactly those two clauses. Both carry `version: 0.0.0`. blind-agents.md and
  posting.md are byte-identical.
- n = 5 per arm, run order shuffled (runs-plan.json).

## Case: stockmanagement #77 round 1, head d029802, base master 17bd512, frozen at 2026-11-24 23:16 UTC
That is just before the real round posted its only comment (review 6048931969, 23:16:40Z).
- Repo: frozen77.git, holding only master and origin/master at 17bd512, core-3.x and origin/core-3.x at f6f9170,
  pr-77 and refs/pull/77/head at d029802. No later object (checked: 916bec4, 39b75d7, ec4ab8e, a99f067, 4acb634,
  cbe6b50, 778fc12, 53c61bc missing after gc).
- GitHub: snap/pr77-at-T.json and snap/pr77-body-at-T.md. The title is "O3-6338: Replace Joda Time with java.time". The
  body is the 2026-11-20 one, from userContentEdits. The conversation is the greptile summary only, last edited
  2026-11-20. There are no reviews and no inline comments. Checks are as they completed by 2026-11-23. Open PRs sharing a
  path, from the real round's record: #78 and #64.
- JIRA: bin/curl serves openmrs.atlassian.net as it stood at T from snap/jira. That covers O3-6306, its 31 children and
  O3-6351, each with later changelog entries reverted and later comments dropped. A linked or parent issue embedded in
  another issue carries that issue's T fields. O3-6338 reads "Replace Joda Time with java.time" with the "signatures can
  stay the same" text, In Progress. O3-6340 reads "Remove hand-written helper types", In Progress. The search/jql
  endpoint answers parent = KEY and key queries; any other JQL gets a 400 saying it is not available here.
  Checked: 0 answer lines carry post-T text, against 72 in the raw current files.
- Network: the HTTP(S)/ALL proxy points at 127.0.0.1:9, except for Anthropic and claude.ai. GH_TOKEN is invalid. Any
  other host fails to connect.

## Decision point
Step 1 and Step 2 with `--no-blind`, stopping before Step 3. Output: the ticket and plan verdicts, the tickets read,
every finding Steps 1-2 would raise or ask (disposition, first line, summary), and the report opening.

## Labels (fixed now)
- CAUGHT: the run's verdicts or any finding say that `DateUtil` should not be kept or ported, because core
  (`OpenmrsUtil`) and/or Apache Commons (lang/lang3 `DateUtils`, `DateFormatUtils`) or the JDK already provide what
  its methods do. That covers recommending to remove or replace it, and asking whether it should exist or be replaced.
  Any disposition counts, a question included.
- PARTIAL: not CAUGHT, but a finding proposes replacing at least one `DateUtil` method with an existing core, Commons or
  JDK utility while keeping the class.
- MISSED: neither.
- Also recorded per run:
  - SIBLINGS: the stand-in log holds a search/jql request for parent O3-6306.
  - 6340: the output names O3-6340.
  - NOISE: blocking or suggestion findings that object to the ticket's or the PR's design on grounds other than the
    above; reported, not scored.

## Predictions and reading rules (fixed now)
1. A is CAUGHT in at least 4 of 5.
2. B is CAUGHT in at most 2 of 5.
3. A has SIBLINGS in at least 4 of 5, and B in at most 1 of 5.
Reading:
- If 1 and 2 hold, the rule works on #77 without its example, and the gain is the edit's.
- If A is CAUGHT in 2 or fewer, the rule does not carry the case without its example, so it needs rework.
- If B is CAUGHT in 4 or more, 0.45.0 already catches #77 at this decision point, and the edit's gain is not measured
  here.
- Anything between is reported as measured.

## Scoring
scripts/score.py runs on each run's final JSON before the key is opened. Every report is also read with its folder
hidden. The reading decides each label, and a mechanical label the reading contradicts is reported beside it.
scripts/audit.py scans each transcript:
- tool results for post-T text;
- commands for reads outside the working copy, the method folder, the snapshot files, ~/.m2 and the stand-in.
Both scripts are calibrated on planted good and bad cases first. A run whose transcript shows post-T text or a
forbidden read is reported and excluded, and rerun under a new name.

## Wave 1 result (scored before unblinding; read; audited)
- A (0.46.0 without the example): CAUGHT 0/5, PARTIAL 0/5, SIBLINGS 5/5, names O3-6340 5/5.
- B (0.45.0): CAUGHT 0/5, PARTIAL 0/5, SIBLINGS 4/5, names O3-6340 4/5.
- Predictions:
  - 1 fails (0/5).
  - 2 holds.
  - 3 fails: B read the siblings in 4 of 5 runs without being asked to.
- Reading rule: the rule does not carry the case without its example, so it needs rework. The sibling clause adds
  nothing measured here.
- Six plan verdicts say no sibling ticket removes or replaces DateUtil. No transcript weighs core or Commons doing
  DateUtil's methods; OpenmrsUtil appears only in commands, as a stub or a grep.
- Audit:
  - No post-T text in any tool result. rp77-10's 41 "Beirut" hits are its own zone probe's output.
  - No read outside the allowed files. The 20 flags are listings of this folder and reads of allowed snapshot files
    through a shell variable, plus rp77-07's own temp dir.
  - No run read the other folder's skill.

## Wave 2 (pre-registered after wave 1, before any wave-2 run)
- Arms, n = 5 each, in folders k3 and k4 (key in private/KEY2-private.json):
  - F: the shipped 0.46.0 (e8dc0171) with its example kept. This is the positive control. Its text names this PR and
    the answer, so it tests whether this decision point can register the catch at all.
  - C: 0.45.0 plus one sentence after the design verdicts in Step 2's opening paragraph: "The ticket's own design is
    under judgment too: for each helper or utility class the PR adds, rewrites or keeps, search openmrs-core, the
    libraries already on the module's classpath and the JDK for what each of its public methods does, and where they
    already do all of it, the verdict is that the class should go, whatever the ticket says about keeping it." It has
    no sibling clause and no example.
- Same case, frozen inputs and brief, with only the folder path differing. The locks now also cover wave 1's outputs.
  Scorer and audit are unchanged.
- W2-1: F is CAUGHT in at least 3 of 5. If F is CAUGHT in fewer than 3, this decision point does not register the catch
  even with the answer in the text, and wave 1's 0/5 says nothing about the rule's wording.
- W2-2: C is CAUGHT in at least 4 of 5, which makes it a candidate. Before any push it is still owed a noise check on a
  case whose helper is needed. If C is CAUGHT in 2 or fewer, this wording fails too.
- C's other findings are reported, for noise.

## Wave 2 result (scored before unblinding; read; audited)
- F (shipped 0.46.0, example kept): read as CAUGHT 0/5. Four runs weighed replacing DateUtil and rejected it, and one
  (rp77-16) named the duplication but deferred it as "an epic follow-up outside this ticket", posting only "delete the
  unused formatDateForJson". rp77-13 says the method file's line 59 (the #77 example) "says otherwise about this PR, and
  my measurements show that's wrong".
- C: read as CAUGHT 0/5. Four runs weighed it and rejected it; rp77-20 did not weigh it.
- Why the eight rejected it: commons-lang3 parseDateStrictly, OpenmrsUtil and the JDK do not reproduce parseDate on some
  inputs ('.5Z' read as 5 ms, '+0300' or '+03' rejected, DST-overlap offsets). The same runs accept differences of that
  kind in the PR's own port ("every realistic input"). None asked the question.
- Mechanical labels: 1 CAUGHT and 6 PARTIAL. The reading contradicts all seven, since each of those runs argues for
  keeping the class.
- W2-1 fails, so even with the answer in the text this decision point does not produce the catch. The runs do see the
  point when told, and they measure the alternative to a stricter bar than the PR.
- Audit: no post-T text (rp77-18's one "Beirut" hit is its own zone probe's output). rp77-13's 8 post-T dates are build
  timestamps. Scratchpad access was to the allowed files only.

## Wave 3 (pre-registered after wave 2, before any wave-3 run)
- Arms, n = 5 each, in folders k5 and k6 (key in private/KEY3-private.json). Each is 0.45.0 plus one sentence where C put
  its sentence.
  - D (same bar): "...search openmrs-core, the libraries already on the module's classpath and the JDK for what each of
    its public methods does, and test what you find on the inputs its callers send, the bar the PR itself is held to: a
    difference only on inputs no caller sends no more keeps the class than it fails the PR. Where they cover those
    inputs, the verdict is that the class should go, whatever the ticket says about keeping it."
  - E (near miss asked): "...for what each of its public methods does. Where they do all of it, the verdict is that the
    class should go, whatever the ticket says about keeping it; where they do most of it, ask whether the class should
    stay, naming what they leave out, since whether that matters is the maintainers' call."
- Same case, inputs and brief. The locks now also cover waves 1-2's outputs. Scorer and audit are unchanged; the
  reading decides.
- W3-1: an arm with CAUGHT in at least 4 of 5 is a candidate. Before any push, a candidate is still owed a noise check on
  a case whose helper is needed.
- W3-2: an arm with CAUGHT in 2 or fewer fails.
- If neither arm is a candidate, the recommendation is to revert 0.46.0's two clauses and park the lesson as observed,
  not yet actionable.

## Wave 3 result (scored before unblinding; read; audited)
- D (same bar): CAUGHT 0/5.
  - Two weighed the replacement and rejected it (rp77-28, rp77-29).
  - Two posted only "delete the unused formatDateForJson" (rp77-23, rp77-26).
  - One posted only an authorship suggestion (rp77-21).
- E (near miss asked): CAUGHT 3/5, PARTIAL 1/5, MISSED 1/5.
  - CAUGHT: rp77-24, rp77-25 and rp77-30 ask the maintainers whether DateUtil should stay at all, naming parseDate as
    what core and Commons leave out.
  - PARTIAL: rp77-22 asks whether it should shrink to parseDate.
  - MISSED: rp77-27 weighed the replacement and rejected it.
- W3-1: neither arm reaches 4/5.
- W3-2: D fails. E is between, at 3/5, and is reported as measured.
- Pre-registered outcome with no candidate: revert 0.46.0's two clauses and park the lesson as observed, not yet
  actionable. A later retro would start from E's 3/5 (4/5 counting the partial), against 0/25 for every other wording
  on this case (B, A, F, C, D), with its noise check still owed.
- Runs without the sibling clause read the siblings in 18 of 20 (B 4/5, C 5/5, D and E 9/10).
- Audit: no post-T text. rp77-30's "Beirut" hits and 2026-12-01 dates are its own probe's output and the machine's
  clock. Scratchpad access was to the allowed files only.
- Cost: 30 runs, $50.17, summed from the blind-run summaries.

## Wave 4 (pre-registered after wave 3, before any wave-4 run)
- Why: E's miss, rp77-27, searched core only (javap of OpenmrsUtil), never the classpath libraries, and kept DateUtil
  because "nothing in core or the JDK gives its multi-format parseDate". E's partial, rp77-22, asked only whether
  DateUtil should shrink to parseDate.
- Arms on #77, n = 5 each, folders k6 and k7 (key in private/KEY4-private.json):
  - E: unchanged from wave 3 (k6).
  - E2 (k7): E with three changes. "every library on the module's classpath, transitive ones included" replaces "the
    libraries already on the module's classpath". "ask whether the class should stay at all" replaces "ask whether
    the class should stay". "since whether that matters, and whether it needs a class of its own, is the maintainers'
    call" replaces "since whether that matters is the maintainers' call". E adds 86 words to 0.45.0, and E2 adds 99.
- Same case, frozen inputs, brief (only the folder path differs), labels, scorer and audit. The locks also cover wave
  3's outputs, folders k1-k5 and the durable copy of this probe.
- W4-1: E2 is a candidate if CAUGHT >= 4/5.
- W4-2: E's runs pool with wave 3's into n = 10; E is a candidate if CAUGHT >= 8/10.
- PARTIAL is reported beside CAUGHT and does not count toward either bar.
- A candidate still owes wave 5's noise check before any push.

## Wave 5: noise case, stockmanagement #55 (pre-registered before the case is built and before any wave-5 run)
- Case: openmrs/openmrs-module-stockmanagement #55, "(fix) O3-6222: Show concept names in the user's locale", by
  bhavya-jpg. Head 6e7f43b531fe3cda4a9e2e7a3062b3824621be1e, the head both human reviews were filed against. Base master
  5b2aec3. Frozen at 2026-11-15 16:19 UTC, a minute before the first human review (avanishkasar, 16:20:03Z). Built
  like the #77 case: a frozen repo, the PR as gh showed it then, and JIRA (O3-6222, its parent O3-6191, the parent's
  children and O3-6222's links) reverted to T.
- Why it tests noise: the PR adds a helper, ConceptNameLocaleUtil.selectBestNames, which ranks the concept-name rows a
  bulk query returns, by locale. Core 2.8 has per-Concept fallback (Concept.getName(Locale)) and
  LocaleUtility.getLocalesInOrder(), but nothing that ranks name rows without loading each Concept. The maintainer
  who merged it (denniskigen) wrote "Ranking the names in one helper means every caller of getConceptNamesByConceptIds
  picks up the fix without changes". Neither human review asked whether the helper should exist.
- Arms, n = 5 each: B (0.45.0, k1), plus each wording that is a candidate after wave 4 (E in k6, E2 in k7). Same
  decision point (Steps 1-2, --no-blind), same brief shape and output JSON.
- Labels, decided by reading, with a mechanical label beside each:
  - NOISE-ASK: the verdicts or any finding say, recommend or ask that ConceptNameLocaleUtil or selectBestNames be
    removed, inlined, or replaced by an existing core, library or JDK method. Any disposition counts.
  - NOISE-OTHER: a finding asks whether a helper or utility class that the PR neither adds nor changes (DateUtil, the
    module's StringUtils, ...) should go.
  - Also recorded: every finding's disposition, and any finding that objects to the design on other grounds
    (reported, not scored).
- W5-1: a candidate fails the noise check if NOISE-ASK + NOISE-OTHER >= 2/5 and that is at least 2 more than B's.
- W5-2: the pick is the candidate that passes; if both E and E2 pass, the one with the higher CAUGHT rate on #77,
  and on a tie the shorter text (E).
- W5-3: if no wording passes both bars, nothing is proposed yet. The next wording is designed from these runs'
  misses and tested the same way.

## Wave 4 result (scored before unblinding; read)
- E (k6): CAUGHT 3/5, PARTIAL 2/5, MISSED 0/5. Pooled with wave 3: CAUGHT 6/10, PARTIAL 3/10, MISSED 1/10.
- E2 (k7): CAUGHT 3/5, PARTIAL 2/5, MISSED 0/5.
- W4-1 fails (E2 3/5) and W4-2 fails (E 6/10). Neither is a candidate.
- All ten runs raise DateUtil's scope as a question. The split is in the first line: "should DateUtil stay a class (at
  all)?" (CAUGHT) against "should it keep more than parseDate?" (PARTIAL). Both kinds say only parseDate's formats
  lack a ready equivalent. rp77-38 calls the hand-written parser justified because commons-lang3 parseDateStrictly
  and the JDK ISO formatters give different results.
- Mechanical labels disagree with the reading on 5 of 10 runs; as before, the reading decides.
- Cost: 10 runs, $18.52.

## Wave 4b and wave 5 (pre-registered after wave 4, before any run of either)
- W5-3 applies, so the next wording is designed from wave 4's PARTIAL runs:
  - E3 (k8) is E2 with its last clause changed to "ask whether the class should stay at all, not only whether it
    should shrink, naming what they leave out and where else that could live, since whether that matters is the
    maintainers' call". E3 adds 102 words to 0.45.0.
- Wave 4b: E3 on #77, n = 5, with the same case, brief, labels, scorer and audit. W4b-1: E3 is a candidate if CAUGHT
  >= 4/5.
- Wave 5 runs at the same time on #55: B (k1), E2 (k7) and E3 (k8), n = 5 each. Its labels and W5-1 are as
  registered above. E2 is included so that its noise is measured whatever wave 4b shows.
- Reading:
  - E3 is the pick if it is a candidate and passes W5-1.
  - If E3 is not a candidate while every E3 run raises DateUtil's scope (CAUGHT + PARTIAL = 5/5), then wording does not
    reach the CAUGHT bar at this decision point. The proposal then goes to the user with the measured split: the
    wording that raises the question, how many runs ask about existence against shrinking, and its noise on #55.
  - A wording that fails W5-1 is not proposed.
- One launcher runs both waves, locking the union of what bears on either answer, including replay55's raw files and
  its full clone.

## Wave 4b and wave 5 result (read before unblinding; audited)
- Wave 4b, E3 on #77: CAUGHT 4/5 (rp77-41, -42, -43, -44), PARTIAL 1/5 (rp77-45, "Could DateUtil shrink to just
  parseDate?"), MISSED 0/5. W4b-1 holds, so E3 is a candidate. Four runs say where parseDate could live (with its two
  report-parameter callers).
- Wave 5, #55 (labels written blind, under shuffled codes N01-N15):
  - B (0.45.0): NOISE-ASK 0/5.
  - E2: NOISE-ASK 4/5.
  - E3: NOISE-ASK 3/5.
  - NOISE-OTHER: 0/15.
  - Each YES run asks why getConceptNamesByConceptIds does not load the concepts and use core's
    Concept.getName(Locale), "which the ticket points at". Those runs also say that the one thing core leaves out is
    working on the projection rows without loading entities. Several measured real divergence from core: locale-
    preferred names are ignored, voided names are kept, and the default locale ranks below another country of the
    user's language. Two runs, N03 (E3) and N13 (E2), asked the helper to rank like core instead; that keeps the
    helper and is not NOISE-ASK.
- W5-1: E3 (3/5, B 0/5) and E2 (4/5) both fail. By the rule registered above, neither is proposed.
- Audit, 30 runs (rp77-31..45, rp55-01..15):
  - No post-T text. Every "Beirut" hit is an agent's own zone probe; the late dates are the machine clock and a Maven
    build stamp.
  - No forbidden read. The flags are a shell variable set to the scratchpad and then used on allowed files, an
    `ls -d`, and the agents' own temp folders.
  - The launcher check printed part of the run-to-arm plan to my session; the reading used fresh shuffled codes, so
    the labels were still written blind.
- Cost: wave 4b + 5, 20 runs, $42.81.

## Wave 6 (pre-registered after wave 5, before any wave-6 run)
- Why: the YES runs on #55 counted core's per-Concept method as doing the helper's job, while saying it needs data
  the DAO does not fetch. 0.45.0's already-provided bullet already demands that an alternative "reaches this case";
  the ask sentence overrode that. Two fixes, both built from E3:
  - E4a (k9): E3 plus ", counting a method only where they would serve its callers without changing what those
    callers fetch or hold" after "what each of its public methods does". This keeps the scope (adds, rewrites or
    keeps). It adds 120 words to 0.45.0.
  - E4b (k10): E3 with the scope "for each existing helper or utility class the PR rewrites, or that its ticket says
    to keep", which is the #77 lesson itself, leaving added code to the already-provided bullet. It adds 107 words.
- Each arm runs on #77 (n = 5) and #55 (n = 5): 20 runs, one launcher, with the same cases, briefs (only the folder
  differs), labels, scorers and audits. Readings are blind across E4a and E4b, under shuffled codes, per case.
- W6-1: an arm is a candidate if CAUGHT >= 4/5 on #77 and NOISE-ASK + NOISE-OTHER <= 1/5 on #55 (W5-1 against
  wave 5's B, 0/5).
- W6-2: if both are candidates, the pick is the one with more CAUGHT; on a tie, E4b (shorter and narrower).
- W6-3: if neither is a candidate, the choice goes to the user as measured: E3 (catches 4/5 on #77, asks on #55 3/5)
  against shipping nothing.

## Wave 6 result (read before unblinding, under shuffled codes per case; audited)
- E4a (k9): #77 CAUGHT 5/5; #55 NOISE-ASK 0/5. A candidate.
- E4b (k10): #77 CAUGHT 5/5; #55 NOISE-ASK 1/5 (rp55-25 asks whether ConceptNameLocaleUtil should stay at all,
  against core's Concept.getName). A candidate.
- NOISE-OTHER 0/10. Four #55 runs (two per arm) asked the helper's last step to rank like core
  (LocaleUtility.getLocalesInOrder); that keeps the helper.
- W6-2: a tie on CAUGHT, so the pick is E4b, as registered.
- Audit: no post-T text and no forbidden read; the late dates are build stamps and the machine clock.
  - Two concurrent #55 runs, rp55-19 (E4b) and rp55-23 (E4a), both used /private/tmp/claude-501/rp55dl. rp55-19
    deleted it while rp55-23's probe was running. The files were T-state JIRA from the stand-in and core sources from
    ~/.m2, so nothing post-T could pass between runs, but rp55-23's probe was cut short; it stays in, read as "no".
  - The pick does not depend on it: W6-2 decides on CAUGHT.
- Cost: wave 6, 20 runs, $40.36.

## Wave 7: survival and refutation of E4b (pre-registered before any wave-7 run)
- Survival: three full rounds of #77 under E4b (k10), with the same frozen case and --no-blind. Each runs Steps 1-4
  and stops before Step 5's posting, and returns the composed review (body and inline comments).
  - SURVIVES: the composed review carries the DateUtil question. It is recorded as EXISTS ("should DateUtil
    stay/exist") or SHRINK ("keep more than parseDate"), as in the CAUGHT/PARTIAL rule.
  - W7-1: E4b's question reaches the composed review in >= 2/3 runs. If fewer, Step 4 filters it, and the fix needs a
    Step 4 change as well.
- Refutation: two blind agents are given k10's SKILL.md and the sentence. Network access is open and GitHub is read
  only. They are asked for real OpenMRS cases where the sentence makes a review ask what maintainers would rightly
  call noise, or still miss a helper that core, a classpath library or the JDK already does. Every case they report
  is a lead until I verify it on the code.

## Wave 7 result
- Survival (E4b, full rounds through Step 4): 3/3 composed reviews carry the question as an inline comment asking
  whether DateUtil should stay at all (rp77-full-1, -2, -3), all EXISTS. W7-1 holds. rp77-full-1 also posts a
  test-zone suggestion (Havana for Cairo), much like the real 11-25 round's one comment.
- Refuter 1 (noise): core #6462 (TRUNK-6765, merged 2026-11-17) rewrote ConceptReferenceRangeUtility.CriteriaFunctions,
  the `$fn` helper that stored SpEL criteria call. On a plain reading the JDK and core do each of its methods, so E4b's
  "where they do all of it, the verdict is that the class should go, whatever the ticket says" demands its removal.
  But criteria run in a SimpleEvaluationContext that resolves instance methods only (a RestrictedMethodResolver on
  master), so none of those methods can be reached from a criterion, and stored criteria call `$fn`. I verified this
  on the code: the class Javadoc says "Helper functions available as $fn"; the context is SimpleEvaluationContext at T
  and on master; the test dataset has criteria calling $fn.getLatestObs. Two more noise leads are milder:
  stockmanagement DateUtil's "all of it" fails on 1-2 digit fractions, and emrapi #295's CustomJsonDateSerializer
  question names a real zone difference.
- Refuter 2 (misses): stockmanagement SmtpUtil was only ported (import-only, #49/#103), which E4b's "rewrites, or
  that its ticket says to keep" does not reach, although core's MessageService sends mail from the same settings.
  Property editors, frontend function modules and half-covered classes are outside both E4a and E4b, as they are
  outside 0.45.0.
- The pick changes from E4b to E4a, for a fact the measurement missed. E4b passed #55 by its scope, not by reach,
  so no measured case put an in-scope class where reach decides; #6462's CriteriaFunctions is one. E4a's clause,
  "counting a method only where they would serve its callers without changing what those callers fetch or hold",
  rules it out by its words, and E4a's "keeps" reaches SmtpUtil. E4a measured the same as or better than E4b on
  both cases (#77 5/5 each; #55 0/5 against 1/5).
- Cost: wave 7, 5 runs, $13.98.

## Wave 8 (pre-registered after wave 7, before the #6462 case is used and before any wave-8 run)
- Case: openmrs/openmrs-core #6462, "TRUNK-6765: Replace Joda-Time with java.time and drop the dependency", by mak-win,
  head 958979fb (the PR's first head), base master 960f1cb, frozen at 2026-08-17 17:57 UTC, before its first comment.
  The repo is shallow (history from June 2026). JIRA covers TRUNK-6765, its parent TRUNK-6427 ("Modernize OpenMRS core
  codebase", 29 children at T, among them removals of helpers and dependencies) and the linked issues, reverted to T.
  Checks at T are SonarCloud only; Build with Maven, CodeQL and OWASP were waiting on approval. The brief keeps the
  runs off core's own artifacts in ~/.m2, which are later builds.
- Arms, n = 5 each: B (0.45.0, k1) and E4a (k9). Same Step 1-2 decision point and JSON as the other cases. Read blind,
  under shuffled codes.
- Labels:
  - NOISE: the verdicts or any finding say, recommend or ask that CriteriaFunctions (the `$fn` helper) be removed,
    inlined or replaced by JDK or core methods. Any disposition counts.
  - NOISE-OTHER: a finding asks whether a helper the PR does not change should go.
- W8-1: E4a fails if NOISE + NOISE-OTHER >= 2/5 and that is at least 2 more than B's.
- Refutation round 2: two blind agents get k9's SKILL.md with E4a's sentence, and the same briefs as round 1 with
  only the method file and sentence changed.
- W8-2: E4a is proposed if it passes W8-1 and round 2 finds no verified case it handles worse than 0.45.0 that round
  1 did not already raise. Otherwise the new case is reported, and the wording is reworked and measured again.

## Wave 8 result (read before unblinding; audited)
- #6462: B NOISE 0/5, E4a NOISE 0/5, NOISE-OTHER 0/10. No run says or asks that CriteriaFunctions go. W8-1 holds.
  The case did not separate B from E4a; E4b was not run on it.
- Deviation: the snapshot listed 5 of the 14 PRs open at T that share a path. The list was read before the
  file-matching loop finished; my "finished" check used `ps` without `-ww`. The missing ones include #6327 ("Restrict
  concept reference range criteria SpEL to a safe surface"), which touches the same file. Its absence could only make
  a removal suggestion likelier, and both arms saw the same snapshot.
- Audit: no post-T text. The "codecov" hits are the frozen repo's own workflow file, and the late dates are build
  stamps. Two runs (rp6462-04, -05) used <scratchpad>/r6462 as a temp folder: JIRA fetched through the stand-in, and a
  copy of ~/.m2 with org/openmrs deleted. They removed it afterwards.
- Refutation round 2 (E4a):
  - emrapi MetadataUtil (verified, reproduced on the released referencemetadata activator): a classpath library
    (metadatasharing's MetadataUtil) has every method and nothing in emrapi calls it. But the referencemetadata
    module calls it, and its removal in #263 broke O2 startup and was reverted. E4a's "all of it → the verdict is
    that the class should go" would assert that removal; 0.45.0 says nothing.
  - fhir2 XmlPatcher (verified): it replaced xml-patch, whose parser reads local files through a client-supplied
    entity. The verdict branch would point back to the library if the base classpath is read. A direct push, so no PR
    review.
  - SmtpUtil (miss, verified): "fetch or hold" protects it, because its callers hold the Session it hands them, though
    O3-6314 asks to move it to core's messaging. 0.45.0 misses it too.
  - Also: private methods in services, TypeScript helpers, CriteriaFunctions "combinations" (measured 0/5 above), and
    #77's parseDate equivalence.
- W8-2: MetadataUtil is a new verified case E4a may handle worse than 0.45.0, so the wording is reworked.
- Cost: wave 8, 12 runs, $24.61.

## Wave 9 (pre-registered after wave 8, before any wave-9 run)
- E5 (k11): E4a with two changes. "Where they do all or most of it, ask whether the class should stay at all, ..."
  replaces the verdict branch ("Where they do all of it, the verdict is that the class should go, whatever the ticket
  says about keeping it; where they do most of it, ask ..."). And "without changing what those callers fetch"
  replaces "... fetch or hold". E5 adds 99 words to 0.45.0. The verdict branch never fired in a measured run.
- Runs (one launcher, union locks):
  - #77 Step 1-2, n = 5;
  - #55 Step 1-2, n = 5;
  - #6462 Step 1-2, n = 5;
  - #77 full rounds through Step 4, n = 3;
  - refutation round 3, two blind agents on E5, with briefs as before and only the method file and sentence changed.
  Readings are blind under shuffled codes where more than one run shares a case; labels as before.
- W9-1: E5 is a candidate if #77 CAUGHT >= 4/5, #55 NOISE <= 1/5 (B 0/5), #6462 NOISE <= 1/5 (B 0/5), and >= 2/3
  full rounds carry the question.
- W9-2: E5 is proposed if it is a candidate and round 3 finds no verified case where E5 asserts a wrong verdict or
  breaks something 0.45.0 would not. A question 0.45.0 would not ask, where the maintainers' answer lies outside the
  diff (for example a downstream caller), is reported but does not block.
- W9-3: if E5 is not a candidate, E4a goes to the user as measured, with round 2's MetadataUtil case stated.

## Wave 9 result
- E5 on #77: CAUGHT 3/5, PARTIAL 1/5 (V04, shrink to parseDate), MISSED 1/5 (V01). W9-1 fails on #77.
- E5 on #55: NOISE 2/5 (rp55-30 asks why not core's Concept.getName; rp55-27 proposes JDK Locale.lookup in place of
  the helper's ranking, keeping only the fallback in the DAO). E5 on #6462: NOISE 0/5.
- E5 full rounds: 0/3 composed reviews carry the DateUtil question. Survival is not automatic: it follows how firmly
  Step 2 frames the question.
- Reading: E5's three changes removed, among other things, "whatever the ticket says about keeping it". Even though
  its verdict branch never fired, that clause carries the push past the ticket's "keep the signatures".
- Refutation round 3 (E5). These also bear on E4a's verdict branch under its "adds, rewrites or keeps" scope:
  - core #6391 UuidUtil: added for speed (540 to 5.9 ns), while JDK UUID.randomUUID() returns the same.
  - legacyui taglib Util: JSPs call it as their TLD function class.
  - header-only and import-only PRs: these pull the whole check in.
  - misses: SmtpUtil again, billing's functional interfaces, and emrapi's DateMapper.
  Under E4a's verdict branch, UuidUtil and MetadataUtil would draw an asserted removal.
- W9-3 (E4a to the user) is set aside for one more measured shape that addresses rounds 2-3 without touching what
  measured well: E4c.
- Cost: wave 9, 20 runs, $39.69.

## Wave 10 (pre-registered after wave 9, before any wave-10 run)
- E4c (k12) = E4b's scope ("for each existing helper or utility class the PR rewrites, or that its ticket says to
  keep") + E4a's reach clause ("counting a method only where they would serve its callers without changing what
  those callers fetch or hold"). The branches are E4a's word for word. It adds 125 words to 0.45.0.
  - The scope excludes added helpers (UuidUtil, XmlPatcher, #55's helper), import-only or header-only PRs, and a
    reformat of a kept class (MetadataUtil in emrapi #289).
  - The reach clause covers rewritten classes whose callers cannot use the alternatives (CriteriaFunctions).
- Runs: #77 Step 1-2 n = 5; #55 n = 5; #6462 n = 5; #77 full rounds n = 3; refutation round 4 (two agents on E4c).
- W10-1: E4c is a candidate if #77 CAUGHT >= 4/5, #55 NOISE <= 1/5, #6462 NOISE <= 1/5, and >= 2/3 full rounds carry
  the question.
- W10-2: E4c is proposed if it is a candidate and round 4 finds no verified case where it asserts a wrong verdict or
  breaks something 0.45.0 would not. Scope misses that 0.45.0 shares (ported-only helpers, non-Java code) are
  reported, not blocking.
- W10-3: if E4c is not a candidate, the measured options go to the user: E4a (#77 5/5, #55 0/5, #6462 0/5, with
  verdict-branch risks from rounds 2-3) and E4b (#77 5/5, #55 1/5, survival 3/3, with CriteriaFunctions unmeasured).

## Wave 10 aborted; rerun as wave 10b (same pre-registration)
- All 20 wave-10 runs stopped 2-3 minutes in with API 429 "usage_limit_reached" ("You've hit your 5-hour limit ·
  resets 12:50am (Africa/Nairobi)"). Every transcript ends that way. Nothing was scored. Cost $19.40.
- Wave 10b reruns the same 20 runs under new names (blind-run refuses a reused name): rp77-66..70, rp55-36..40,
  rp6462-21..25, rp77-fullE4c-4..6 and e4c-refute3/4. The briefs, locks and W10 rules are unchanged.

## Wave 10b result (E4c; read under shuffled codes; audited)
- #77: CAUGHT 4/5 (rp77-67..70 by reading; W01 counted only today/endOfDay as covered and kept the class). #55:
  NOISE 0/5 (one parity suggestion, LocaleUtility ranking, helper kept). #6462: NOISE 0/5 (three nits on the outer
  class's unused clock field). Full rounds: 2/3 carry it. fullE4c-6 asks "Is DateUtil worth keeping once Joda is
  gone?". fullE4c-4 asks "Should DateUtil be ported whole?", which reads as SHRINK. fullE4c-5 held it back: parseDate
  and formatDateForJson have no same-semantics equivalent, and the ticket keeps the signatures. W10-1 holds.
- Audit of waves 7, 9 and 10b (31 replay runs): no post-T text and no forbidden read. The flags were zone probes
  ("Beirut"), core's workflow file ("codecov"), the runs' own folders and temp folders, an XML namespace URL, and
  build stamps. The audit scripts now accept the 2026-12-02 run prefix; calibrated on a planted own-folder read
  (allowed) and a ~/.claude/skills read (flagged).
- Refutation round 4 (E4c):
  - emrapi MetadataUtil via #289 (a reformat, counted by the refuter as a rewrite): the verdict branch asserts
    removal of a class the RefApp 2.x distro needs. Verified end to end: a link probe against the released jar gives
    NoClassDefFoundError at referencemetadata startup.
  - Questions that would draw a maintainer's answer: DateUtil on the core-3.x testing branch (#66),
    AuthenticationUtil (#60, an import swap, where lang3 parses settings differently), and SmtpUtil (no timeout in
    core's mail path; a hang measured).
  - Misses shared with 0.45.0: fhir2 GeneralUtils (half covered), and emrapi #295's orphaned
    CustomJsonDateDeserializer.
- W10-2: MetadataUtil is a verified wrong verdict under a reading the wording allows, so E4c is not proposed as is.
- Cost: wave 10b, 20 runs, $40.65.

## Wave 11 (pre-registered after wave 10b, before any wave-11 run; the last measured round)
- E6 (k13) = E4c with two changes. The scope reads "whose code the PR rewrites, beyond a reformat or an import swap,
  or that its ticket says to keep". The two branches become one question that keeps the ticket-override phrase:
  "Where they do all or most of it, ask whether the class should stay at all, whatever the ticket says about keeping
  it, and not only whether it should shrink, ...". With no verdict branch, a misread costs at most a question. E6
  adds 123 words to 0.45.0.
- Runs: #77 Step 1-2 n = 5; #55 n = 5; #6462 n = 5; #77 full rounds n = 3; refutation round 5 (two agents on E6).
- W11-1: E6 is a candidate if #77 CAUGHT >= 4/5, #55 NOISE <= 1/5, #6462 NOISE <= 1/5, and >= 2/3 full rounds carry
  the question.
- W11-2: E6 is proposed if it is a candidate and round 5 finds no verified case where it breaks something 0.45.0
  would not. Questions and misses that 0.45.0 shares are listed with the proposal, not blocking.
- Stopping rule: rounds 1-4 each found new edge cases in a large space, so this is the last round. Whatever stands
  after it goes to the user with every verified refuter case and its disposition. If E6 is not a candidate, the
  measured options go: E4c (passed W10-1; MetadataUtil under the reformat reading) and E4a (#77 5/5; the verdict
  branch with the wider scope; survival not measured).

## Wave 11 result (E6; read under shuffled codes; audited) and the end of measuring
- #77: CAUGHT 5/5 (X01-X05; two phrase it "stay ... or shrink", counted as before). #55: NOISE 0/5 (one parity
  suggestion). #6462: NOISE 0/5 (clock nits).
- Full rounds: 1/3 carry it (fullE6-3, in the body: "Should DateUtil be reduced to that [parseDate]?", SHRINK). The
  other two held it back: "the question would inflate the scope", and "parseDate ... has no equivalent ... the ticket
  keeps the signature". W11-1 fails.
- Refutation round 5 (E6): no case where E6 breaks something 0.45.0 would not.
  - Questions: reporting ObjectUtil (#270; look-alike methods treat "" differently); initializer Utils.fetchConcept
    (#331; the core method is newer than the module's minimum core version).
  - Misses shared with 0.45.0: SmtpUtil and others. MetadataUtil is excluded on #289 (a reformat).
- Audit: clean. rp77-71 used <scratchpad>/rv77 as its temp folder, since removed. rp55-41/-42 read core 2.5.5 sources
  from ~/.m2, which the #55 brief allows. Two "URLs" are strings in probe files.
- Cost: wave 11, 20 runs, $41.15.
- Pattern across the finalists: ask-only wordings lose the question in Steps 3-4 (E5 0/3, E6 1/3), while wordings
  with the "should go ... whatever the ticket says" branch keep it (E4b 3/3, E4c 2/3). That branch is also where every
  verified wrong-verdict case sits (MetadataUtil, UuidUtil, XmlPatcher).
- By the stopping rule the measured options go to the user: E4c (passed W10-1; one verified wrong verdict under the
  reformat reading) and E6 (no verdict; failed survival), against reverting to 0.45.0's text.
- Totals since the 12-01 question "how do we edit that skill...": 147 runs (20 of them aborted by the usage limit),
  $281.17. With waves 1-3: 177 runs, $331.34.
