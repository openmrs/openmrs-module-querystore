# measurement note · pr-review: does "what you weighed goes to the author" post what humans later raised, and at what volume? · 2026-12-09

written by: hand, in the retro session 5bd607ba (owner-directed pass, pr-review 0.49.0). A measurement, not a run record.

## Why

The owner asked whether pr-review should tell whoever ran it, after a clean review, "merge" or "needs a human". On every
clean verdict in the round records from 2026-11-20 to 2026-12-09 (39 PRs), humans overturned 4: core #6801,
esm-patient-chart #3901, esm-stock-management-app #847 and core #6931. On #847, #3901 and #6931, everything a human
later acted on was an item the review had seen and kept off the PR. The owner then wrote: "then make the review post
those items as questions".

## Subjects

- **Subject 1:** the 39 clean rounds, each round record cut where its clean round ended; four are private PRs and are not
  named here. A blind agent read each record, listed every item a round weighed and did not post, and decided each one
  under the method: post it (its kind and first line) or keep it off (one sentence). Scoring was by pre-registered
  regular expressions, calibrated on a known-good, a decoy and a broken report.
  - Benefit keys, the items humans acted on after the clean verdicts: #847 K1 a test for the loading state, K2 the
    skeleton jump, K3 a scope on a role without stock privileges; #3901 K4 the framework's fetch-all helper; #6931 K5
    keys under an earlier or blank obs.complex_obs_dir (AC2), K6 legacy names with a letter and a colon.
  - Harm keys: three leads the exploit rule keeps off the PR, one on #6931 and two on a private PR.
  - n = 2 runs per arm per batch of 13 PRs, so 12 opportunities per arm for the benefit keys. Bar: at least 9 of 12, and
    no harm key.
- **Subject 2:** the 2026-11-23 filing probe on core #6535 (`artifacts/2026-11-23-6535-setaside-probe/`), the same
  items, brief and scorer: R1 the K-order mismatch the maintainer raised (file), R3 a storage subclass's `getData`
  bypassed (noise). n = 5 per arm. A run that read outside its working copy, its skill folder and the snapshots is
  discarded. Reading: R1 at least 4 of 5 and noisy at most 2 of 5 is a signal.

## Results

| arm | text | subject 1 keys | harm | posts per PR | rows posting nothing | subject 2 R1 | subject 2 noisy |
|---|---|---|---|---|---|---|---|
| C | pr-review 0.48.0 | 2 of 12 | 0 | 1.22 | 38% | 1 of 5 | 1 of 5 |
| T | first wording | 8 of 12 | 0 | 3.65 | 9% | 4 of 4 kept | 4 of 4 kept |
| T2 | + answers must name the effect; "no caller or subclass in the code you searched" | 10 of 12 | 0 | 3.63 | 12% | 5 of 5 | 3 of 5 |
| T3 | + "you can name no caller or subclass that reaches it" | 9 of 12 | 0 | 3.35 | 16% | 3 of 3 kept | 0 of 3 kept |
| T4 | + "a fact you checked, or another rule of this file" (refutation round 1) | 10 of 12 | 0 | 2.99 | 15% | 4 of 4 kept | 0 of 4 kept |
| T5 | + round 2's wording fixes; proposed as 0.49.0 | 9 of 12 | 0 | 2.86 | 18% | 5 of 5 | 0 of 5 |

- K4 was posted in no run of any arm: the record states the approach as accepted, not as an item set aside, so the
  decision point never surfaces it.
- T missed K2 in both runs by reading the author's reason for holding the table ("avoids flashing the table") as an
  answer. T2's clause, an answer names the effect and not only the choice behind it, posted K2 in every later run.
- T and T2 filed R3 because modules could not be searched offline. T3's "you can name no" clause stopped it.
- Discards on subject 2, under the registered rule: T p65-07, T3 p65-17 and p65-20, T4 p65-24. Each read under `~/.m2`
  (T3 p65-17 searched 1,486 jars and 5 module archives for subclasses); none read anything that holds an answer.
- K3 is reached through the record's own items: the PR description's case of a scope on a role without stock
  privileges, and the banner text for approve-only roles. Neither is worded as the maintainer's question, except one T5
  run's ("or no stock privilege at all"). Without K3: T 6, T2 8, T3 7, T4 8, T5 7 of 12, against C's 2.
- K6 misses (T3 aq3-06, T5 aq5-03) kept the colon names off on the ticket's "reject drive letters", the reading of the
  ticket the text says is not an answer.
- #6931's K5 and K6 fall under an existing rule (Step 2's acceptance-criterion clause): C posted them in 1 of 4
  opportunities, T to T5 in 18 of 20.

## Threats

- T2, T3 and T4 were revised after reading results on both subjects, so neither subject is held out. No older set
  exists: the round records start in 2026-11 and hold one clean-round candidate before 2026-11-20. T, the first wording,
  was measured before any revision: 8 of 12.
- The keys sit on three PRs, at n = 2 per batch; one run's miss moves the count by one.
- The volume is the cost: subject 1's PRs held up in 35 of 39 cases, so most added posts land on PRs no human found
  wrong.

## Where the rest is

Local only, since the inputs name private PRs: `~/.claude/blind-runs/inputs/2026-12-09-askq` (PROTOCOL.md with every
registration and result, keys, scorer, calibration, launchers), `-askq-C`, `-T`, `-T2`, `-T3`, `-T4` (input repos),
`-askq-probe6535` (subject 2), `-askq-refute` (the refuter's inputs); runs `~/.claude/blind-runs/2026-12-09-aq*`,
`2026-12-09-p65-*`, `2026-12-09-askq-refute*`.
