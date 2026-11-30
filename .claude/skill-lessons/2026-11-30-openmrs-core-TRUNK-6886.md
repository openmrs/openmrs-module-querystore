# resolve-ticket 0.29.1 · openmrs-core · TRUNK-6886 · 2026-11-30
outcome: aborted (condition 1: the session was launched in chartsearchai, the ticket is openmrs-core) — draft PR #6863 opened by hand instead
rounds: 0   cycles: 0   verifier: skipped (pipeline not armed; runtime checked by hand with docker: nightly image + MariaDB 10.11, 2.6.17 database copies)
context: compacted before Step 1 (session continued from a summary) · peak not surfaced
transcript: ~/.claude/projects/-Users-danielkayiwa-Projects-openmrs-chartsearchai/a0d11885-bdec-4f2b-89ac-0ae8e9636f0a.jsonl

## Refuted by measurement
- the ticket comment's fix, "read core.version and the module versions with plain SQL as DatabaseUpdater.updatesRequired() does" -> on master, that read (own DriverManager connection) turns 4 tests red, among them the pre-existing runModuleSetupOnVersionChange_shouldExecuteLiquibaseAndStoreNewVersion (activator gets null, not "1.0.0"): another connection cannot see the transaction's own write · cost: 1 probe run
- "the regression test covers both version reads" (implicit in the plan) -> reverting getStoredModuleVersion() alone reddens nothing (M3); the pre-Liquibase module reads live in runCoreSetupOnVersionChange(), which a unit test cannot run without core Liquibase · cost: 1 probe run; recorded as residue in the PR body

## Raised by a fresh agent, missed by the author
- [pre-PR blind refuter 2, previous session] no regression test for a schema without the 2.7.x columns · blocking for the PR · cost: 0 rounds (the PR adds it)
- [pre-PR blind refuter 1, previous session] reads inside @Transactional runCoreSetupOnVersionChange + Liquibase ALTER on another connection = MySQL metadata-lock wait once TRUNK-6887's loop is fixed · non-blocking here · cost: 0 rounds (PR body "Not done here")

## Where a skill blocked or contradicted this run
- resolve-ticket:Step 1 guard — the ticket was for openmrs-core, the session's launch directory chartsearchai. EnterWorktree accepts only worktrees of the launch repo or a repo nested in it, cd does not persist outside the working directories, and the gate, gh and the reviewers key on the cwd, so the pipeline could not be armed. The user asked for a pull request, so it was opened by hand as a draft (TDD, mutation probes, full build, docker A/B) and the review loop was left for `pr-harden 6863` from a session in openmrs-core. Cost: no fresh-agent review round on the PR before it went public as a draft.

## Declined
- none

## Assumptions review overturned
- none
