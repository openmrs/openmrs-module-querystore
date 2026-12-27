---
name: skill-retro
description: Turn the run records the pipeline skills leave behind into skill improvements — read the accumulated evidence, propose edits where a lesson is corroborated or the owner directs one, have every proposal refuted by a fresh agent, prune as much as you add, then version-bump and push. Also runs the mechanical self-contradiction linter over the skill files. Use when asked to improve the skills from what recent runs learned, or on a cadence. Trigger phrases include "improve the skills", "add this to the skill", "mine the review sessions", "run the retro", "what did the last runs teach us", "skill-retro".
argument-hint: "[mine] [--since <date>] [--lint-only] [--dry-run]"
version: 0.10.3
---

# Skill retro — evidence in, governance change out

`resolve-ticket` and `pr-harden` each append a **run record** when they finish, and so does a `/harden` invoked on its own. This skill turns
those records into edits to the skills themselves. It exists because the alternative — each run
editing the skills at its own end — is worse in four measured ways, and those four are the whole
design rationale:

1. **A run cannot grade its own lessons.** Measured on run seven: the orchestrator's own
   retrospective claim about why two rounds shared a sha was false, and survived until someone asked
   for it in writing and it got checked. A step that derives and commits in one motion ships that.
2. **The best lessons are not the author's.** Run seven's most valuable change — pin the rule
   structurally instead of bending the design to be observable — came from an adversarial fresh
   reviewer. Self-retrospection systematically misses that class.
3. **One run cannot tell a pattern from noise.** The strongest rules in these skills cite several
   runs, and read "the recurrence stopped only when…". A per-run commit structurally cannot produce
   that shape.
4. **Append-only growth dilutes.** The governance surface was 1715 lines across four skills when this
   skill was written. These files are read by agents whose compliance falls as the document grows, so
   every addition has a cost and something has to push back.

So: capture is automatic and belongs to the pipeline skills. Derivation and commit are here.

## Step 1 — Read the evidence

Records live in `~/.claude/skill-lessons/*.md`, one per finished run, or several where a later run on
the same ticket and date appended to it, each opening with its own `# ` header — a file newer than
`LAST` can carry records an earlier window already counted, so count only the records `REJECTED.md`
does not already name. **Draw nothing from `confidential/`**: it holds the records of runs on
private tickets. Read only its `PRS` and its file names, and only so that no proposal, commit or file in the public repo
names a key or PR it lists, or a session path that carries one. Each top-level record is written by
the skill that ran — or, for a run that ended without writing one, by the `ticket-pool` driver,
which marks its own file as driver capture and says which sections nobody observed. Read those as
evidence that a run ended that way, and corroborate nothing else from them. **The store also holds measurement notes, defect
notes and hand-written captures, so a file count is not a run count** — read each file's own header
for what it is and for which skill, if any, wrote it. A `/harden` invoked on its own wrote none before harden 0.45.0.
Read every record since the last retro (the last one is recorded in `~/.claude/skill-lessons/LAST`,
if present; `--since <date>` overrides). **Step 6's comparison is owed BEFORE this read, not only
after the push** — this step depends on the store being in sync and Step 6 is where that is checked,
so a pass that reads first reads a store nothing has verified. Measured 2026-09-20: `origin/main`
held three 2026-09-17 files this machine did not, two of them notes about the very window being read
and one a proposal marked as never refuted. Bring anything missing down before reading, but nothing whose name `confidential/` holds.
Say how many records you read and which runs they cover — a
retro over one record is a retro that cannot corroborate anything, and should say so rather than
proceed as if it could.

Each record carries, per run: what the refutation gate objected to and whether it settled; every
finding a FRESH agent raised that the run's own author had missed, with its round; every claim a
measurement refuted; every place a skill's own text blocked or contradicted the run; what was
declined and why; and the rounds or cycles each cost.

**Mining the review sessions** (`mine`, or the owner asking to mine past pr-review sessions) reads the sessions
themselves, where most review lessons never reach a record. Outside CI, run
`python3 ~/.claude/skills/skill-retro/mine/mine.py`. It mines every pr-review session active since the watermark
`~/.claude/pr-review-mining/MINED`, and its headless readers, judges, synthesizers and two mergers write
`final/skill-text/report.md` and `final/machinery/report.md` under `~/.claude/pr-review-mining/<date>/`. The same
command resumes a stopped run, and only a complete run moves the watermark. Present the two lists to the owner. Each
change they direct, with their words quoted, is owner-directed and goes through Steps 4 to 6. What they decline goes in
`REJECTED.md`, where the next run's mergers read it. After editing the script, run its `--self-test`; `--dry-run`
measures without agents. A memory changed before the window reaches the readers only through a one-time
`--memories-since <date>` backfill, which a run after a change to what `memories()` reads owes: on 2026-11-20, 486 of the
953 memory files, six readers.

## Step 2 — Run the mechanical linter

`python3 <this dir>/skill-lint.py [roots…]` — defaults to `~/.claude/skills`. It checks only what a
script can decide: a count stated over a list of a different length, a state field documented but read
by no gate script, missing frontmatter, a `$` followed by a digit in a SKILL.md, which the Skill tool
replaces with an argument, and a SKILL.md, or a role file beside one (any other top-level
`*.md` but `evidence.md`), whose word count differs from its budget in
`<this dir>/skill-budgets.json`, or that has none. Exit 1 if it reports anything, 2 if it found no
skill to check. With `--against <ref>`, run from the source repo, it also fails a budget that rose since
`<ref>` with no matching entry in that table's `raises` — `{"from", "to", "why"}` — and `pool-run`
runs it that way after every retro, against the head the retro started from.

**What it does not check is the interesting half, and do not let its green fool you.** A skill
contradicting itself in SUBSTANCE — `harden` Phase 2 mandating four *parallel* agents while every
brief told each to mutate the shared worktree — is not mechanically decidable, and that one cost two
of four agent reports on run seven. Nor can any such check see a field that OUGHT to exist and does
not, which is what the same run's `awaiting` gap was. Both classes are Step 3's job.

`--lint-only` stops here.

## Step 3 — Propose, with a corroboration bar

A lesson earns a proposal when **any** of these holds. State which, per proposal:

- it appears in **two or more** run records;
- it appears once and **cost two or more rounds or cycles** in that run;
- it is a skill **contradicting itself, or contradicting its own gate script** — valid from a single
  instance, because the contradiction is a fact about the document rather than an inference about the
  world.

Anything below the bar goes in the report as *observed, not yet actionable*, with the count so far.
That list is the whole point of keeping records: a lesson seen once is not discarded, it is waiting.

**The owner can direct a change instead** ("add this to the skill"): quote their words. That stands
in for the bar, not for Step 4's prune question or Step 5's refutation of the exact diff, and the
report marks it owner-directed.

**Write the guard, not the diagnosis, when the cause is not established.** Run seven left two
`pr-<n>-r<round>` refs sharing a sha, consistent with three different mechanisms and decidable by
none of the surviving evidence. The proposal that shipped states the check and explicitly refuses to
name a cause. A guard is worth having when the cost of the case it catches does not depend on how the
case arose — say that, rather than inventing the mechanism the reader expects.

## Step 4 — Prune as much as you add

For every proposed addition, answer in the report: **which existing rule does this subsume, retire or
render stale?** Net growth needs a sentence justifying it, and Step 2's linter holds each SKILL.md and role file to
its word count in `skill-budgets.json`: pay for growth with a prune in the same pass, or raise that
file's budget in the same commit, with the sentence as the `why` of a `raises` entry naming the
exact rise (a new file's budget rises from 0), and put it in the report too; a file you prune has its
budget lowered in the same commit. And:

- **Never delete a measured rule without recording the measurement that retires it.** These skills
  are full of rules whose whole value is the measurement behind them; a rule deleted silently is a
  measurement thrown away, and the next run re-learns it the expensive way.
- **A skill with an `evidence.md` keeps what its rules rest on there, not in SKILL.md.** A new rule
  goes into SKILL.md, or into the role file of the agent that acts on it, as a run needs it; its incidents, dates and measurements go into evidence.md
  under the same heading, quoting the rule and naming the version that added the entry, and so does
  the measurement that retires one. A passage
  moved there stays on the record, so moving it is not a deletion under *Never delete a measured
  rule*.
- **Prefer deleting an unsupported clause to rewording it.** Measured across three cycles of run
  seven: every correction that replaced a false claim with a better-sounding one introduced a new
  false claim. The recurrence stopped at deletion.
- **Do not add a count a later reader must re-measure**, and treat *any*, *only*, *exactly*, *all*,
  *never*, *cannot* as the same defect in different grammar. Five such claims went stale on that run.

## Step 5 — Refute every proposal, with a fresh agent

One agent, read-only and blind: run it with `~/.claude/bin/blind-run`. **Never a fork**, which inherits the reasoning
that produced the proposals, the one thing this step is for, and not an Agent-tool subagent either, which loads this
folder's memory index and with it notes on what it judges (measured 2026-11-20). Give it the proposals, the run
records they rest on, and the current skill text, with its role files and evidence.md where it has them. Do not give
it your argument for why they are right.

It answers, per proposal: does the record actually say this? Is the corroboration bar really met
(owner-directed: are the quoted words the owner's), or
is one sighting being counted twice because two records describe one event? Does the proposal
contradict an existing rule, or re-propose something a skill records as measured and rejected? Does it
add a claim nobody has checked? Would the edit have prevented the thing it cites?

**An objection without a citation is not an objection** — it must point at a run record, a line of a
skill, or a recorded measurement. A blocking objection whose citation settles it: drop or revise that
proposal. One that leaves the question open: park the proposal as *observed, not yet actionable*
rather than arguing. There is no deadline here, and a rule added wrongly is more expensive than a rule
added late.

## Step 6 — Apply, bump, push

Apply the surviving proposals. Then, per skill touched:

- bump `version:` in the frontmatter — minor for a new rule, patch for a correction;
- re-run the linter with `--against origin/main` and leave it at zero for the files you touched;
- copy the skill into any clean checkout of `openmrs/openmrs-module-querystore` — which checkout does
  not matter, since every commit is pushed — and verify with `cmp`, AFTER the push below, that the
  live copy and the PUSHED copy are byte-identical, **including any `*gate*.sh`, any
  `evidence.md` and any role file**, and so is this skill's `skill-budgets.json`, whether or not a budget changed. Read
  the pushed
  copy as `git show origin/main:<path>` after a `git fetch`, never off a working tree: a checkout
  behind `origin/main` reports drift that does not exist, and which checkout is the stale one does
  not hold still — 2026-09-07 it was the pool's, 2026-09-13 the other. **Fetch immediately before the
  comparison you report, not once at the top of the step**: on 2026-09-16 another session pushed its
  own retro between a window's fetch and its all-clear, so that green was measured against a
  superseded `origin/main` and only a re-fetch showed it. The registered hooks under
  `~/.claude/hooks/` are SEPARATE copies, so a skill push alone leaves the gate running old logic;
- **and `cmp` the live SKILL copy of each gate against the live HOOK copy** — `~/.claude/skills/<skill>/
  <gate>.sh` against `~/.claude/hooks/<gate>.sh`. Four copies need THREE equalities to be transitively
  identical and the two below state only two disjoint pairs, so without this one the repo's skill copy
  may drift arbitrarily from the repo's hook copy with every check green. That is the edge that matters:
  each skill's own install line is `cp .claude/skills/<skill>/<gate>.sh ~/.claude/hooks/`, so the
  uncopied one is what becomes the registered gate on the next machine;
- **and `cmp` `~/.claude/hooks/` against the pushed `.claude/hooks/`, every file, whether or not a skill
  changed.** That directory is what `settings.json` actually runs, so each gate now exists in THREE
  copies (live hook, live skill, repo skill) plus its repo hook copy, and `git-restore-backup.sh` exists
  only there — it is not a skill and matches no `*gate*.sh`, so the clause above never reached it. Added
  2026-08-27, when it was vendored: the first draft of this step's wording created a fourth copy with no
  sync obligation, which is the drift class the whole bullet opens by naming;
- **and `cmp` `~/.claude/CLAUDE.md`, and every file it `@`-imports, against the pushed `.claude/`
  copies, whether or not a skill changed.** The user-level instructions every session loads, vendored
  path-for-path, match no clause above — the same fourth-copy drift the bullet above names. Measured
  2026-09-15: that path is ALSO loaded as project memory when cwd is this repo, which is why the
  root `CLAUDE.md` names it;
- one commit in the repo's own voice — `<skill> <version>[, <skill> <version>]: <lowercase summary>` —
  whose body cites the run records, and which says for each change what corroborated it;
- push, then write today's date into `~/.claude/skill-lessons/LAST`.

**And mirror the evidence, in the same commit, whether or not a skill changed.** `~/.claude/skill-lessons/`
— every run record, `REJECTED.md` and `LAST`, but never `confidential/` — belongs in the source
repo's `.claude/skill-lessons/`, `cmp`-verified like the skills. A top-level record that names a key
or PR `PRS` lists moves under `confidential/` first, and its copy in the repo, if the repo holds
one, goes with `git rm -f`; say in the report that the repo's history still holds that copy. Before `git commit -F <message-file>`, with the message already in that file,
this lists what the message and the staged diff, deletions left out, name of one — no output, or `awk`'s *can't open file*, for an empty or missing `PRS`, which the test
skips because this shell's `grep` reads an empty pattern list as matching everything:
`[ -n "$(awk NF ~/.claude/skill-lessons/confidential/PRS)" ] && { cat <message-file>; git diff --cached --diff-filter=d; } | LC_ALL=C grep -anwiF -f <(awk 'NF {print $NF; split($(NF-1), p, "/"); print "pull/" p[7]; print "pulls/" p[7]; print "#" p[7]; print "PR " p[7]; print p[5] "#" p[7]; s = p[5]; sub(/^openmrs-(module-)?/, "", s); print s "#" p[7]; print "pr" p[7]; print "pr-" p[7]}' ~/.claude/skill-lessons/confidential/PRS)`
— `awk` spelling each PR the ways records name one. Resolve every line it prints, a hit's record
being the nearest `diff --git` line above it, and a hit with none above it the message's; one naming another repository's issue or PR
of the same number neither moves a record nor blocks the commit.
The store is the corroboration itself: the counts that decide the Step 3 bar, and the killed
proposals with the evidence that would reopen each. Left on one machine it is lost with that machine, and
unavailable to anyone else running these skills. **A retro that applies NOTHING still
commits here**, because the parked counts and the new records are its whole output — that is the pass
most likely to skip this step and the one whose evidence is easiest to lose. `~/.claude/pr-review-rounds/`, `~/.claude/pr-review-mining/`, `~/.claude/blind-runs/`, `~/.claude/pr-review-voice.md` and `~/.claude/pr-review-recipes.md`, the per-PR round records pr-review keeps, the mining runs, blind agents' folders, and the account owner's measured voice and this machine's how-tos pr-review reads, are local and stay out of the repo.

`--dry-run` stops before applying and prints the proposals with their corroboration and objections.

## Reporting

- how many run records were read, and which runs;
- linter findings, and what was done about each;
- per applied change: the rule, what corroborated it, and what it pruned;
- per parked lesson: the observation and its count so far;
- every proposal the refuter killed, with its citation. **This list is the evidence the bar is real** —
  a retro that applies everything it proposed did not have a bar;
- the output of `~/.claude/bin/owed`, so what is still waiting reaches the owner every retro;
- every decision still the owner's, restated under **Still the owner's:** in this pass's `REJECTED.md` section, since
  `bin/owed` reads only the latest such list (a decision recorded in prose on 2026-11-08 appeared in neither of the next two).

## Anti-patterns

- **Don't retro a single record.** Corroboration, or the owner's direction (Step 3), is what separates a
  rule from an anecdote; with one record and no such direction, run the linter, park the observations,
  and stop.
- **Don't let the skills grow every time.** A retro whose net effect is +200 lines has moved the
  problem rather than solved it. Pruning is Step 4, not a nicety.
- **Don't write a lesson as a rule when the cause is unknown.** Write the guard and say the cause was
  not established.
- **Don't skip Step 5 because the proposals look obvious.** Obvious-and-wrong is the whole failure
  mode these skills document; four false premises died at exactly this gate on run seven.
- **Don't edit a skill you have not read in this session.** These files carry rules whose reasons are
  measurements; an edit made from the diff alone re-opens something that was closed deliberately.
  Where it has an evidence.md, read the entry of any rule you change or delete, and update the rule
  it quotes.
