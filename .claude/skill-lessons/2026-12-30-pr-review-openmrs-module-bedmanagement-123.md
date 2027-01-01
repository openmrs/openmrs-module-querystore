
# openmrs-module-bedmanagement #123 rounds 1 to 6: "core master cannot be tested" was owed for six rounds, and the module has a branch for it

- PR https://github.com/openmrs/openmrs-module-bedmanagement/pull/123, found in round 7 at head c1af789f. No reviewer raised it and nothing posted was wrong. It cost the user a finding.
- What was missed: rounds 1 to 6 each wrote "the suite on core master needs the implementation, the module does not compile against 3.0.0-SNAPSHOT". True of `master`, but the module keeps
  a `core-3.x` branch for that core line, since 2026-10-10. That branch still has the bug the PR fixes: with its old handler, 4 of the PR's 12 integration tests fail there, both
  "Rejected visit edit was stored". The PR's commit, ported, passes all 139 tests on core 3.0.0-SNAPSHOT. Nobody had told the user that merging leaves the bug on `core-3.x`.
- Seen or not: the compile failure was seen and its reason was repeated from round to round. No round listed the repository's branches.
- How round 7 found it: it asked who a merge reaches, looked up which branch serves each core line, and saw the old class still there.
- Rule that should have caught it: Step 1's `backport` bullet covers a label only, and Step 3's "on each core line the module supports" does not say that a line can live on another branch.
  What would have worked: in round 1, `git ls-remote --heads origin`, and for each branch that builds, `git grep` for the code the PR changes.
- Second item, the same shape: round 5 set the emrapi loop aside because "it skips admitted patients". It does not when `emrapi.inpatientVisitExpireHours` is set. Reading the method to its
  end in round 7 showed it. The set-aside itself still holds, for another reason (the base stores the same edit, and the module never sees the rejection).
- Session faa4fd7f-f8bf-47bc-97ad-6207abeaa1fe (round 7).
