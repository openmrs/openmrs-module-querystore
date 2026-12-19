# Round 1's posted fix (v3) proved wrong in round 3: bedmanagement #123

- PR https://github.com/openmrs/openmrs-module-bedmanagement/pull/123, found in round 3 at head 7851d158 (the fix was
  posted in round 1 at head 1d1a7362, comment 4901904860, review 6317088664).
- What was wrong: round 1's blocking comment A suggested a MethodInterceptor that skipped its own transaction when
  `TransactionSynchronizationManager.isActualTransactionActive()`. Inside a caller's transaction that catches a REFUSED
  bed release (user without Assign Beds / Edit Admission Locations) and commits, that shape stores the visit's stop with
  the bed still held, on core 2.7.0 and 2.9.0-SNAPSHOT (R3ScopeProbeTest s9, arm v3t): the very defect comment A was
  raised for. The author's 7851d158 dropped the bypass (TransactionTemplate always joins), which fails the caller's
  commit instead and stores nothing.
- Seen or not: never noticed. Round 1 probed caller transactions only with REJECTED saves (rollback-only marking),
  and refused releases only without a caller transaction; its two fix refuters did not try the combination either.
- Rule that should have caught it: Step 3's privilege/scope bullet ("where it says 'only when' or 'unless', also run
  with that condition false and the privilege it names withheld"). v3's "only when no transaction is active" was such
  a condition; it was never run false with the privilege withheld.
- Session 45fb0d17-92d4-42a4-9e28-5c16736fab9e (round 3).
