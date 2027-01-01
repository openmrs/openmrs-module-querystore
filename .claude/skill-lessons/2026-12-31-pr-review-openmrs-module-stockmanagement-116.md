# openmrs-module-stockmanagement #116 rounds 1 to 3: a README sentence set aside three times because the code under it is the base's

- PR https://github.com/openmrs/openmrs-module-stockmanagement/pull/116, posted in round 4 at head 6701af9, review 6568221714.
- What was wrong: README l.149 says users with a scope at a Main Store location are notified about every location's expiring batches. The job does that
  only when it has nothing else to alert them about, and once a ward user was alerted they never get the ward's batch (three runs measured). My own round 1
  suggestion for that bullet carried the claim.
- Seen or not: seen in every round (my own lead in round 1, blind agents in rounds 2, 3 and 4) and set aside as "the job's lines are the base's, and the
  base README said the same". That fact covers the job. It does not cover the sentence, which this PR rewrites.
- Rule that should have caught it: Step 4's list of facts that keep an item off says "on lines the PR leaves alone". Judge that per line: a claim in prose
  the PR rewrites is the PR's own, even when the code it describes is not.
- Also: round 3's record said every other mutant was red, while one of the script's mutants (direct-privilege-only-parents) had no log and was never run.
  It survives. It is an invented condition on a base line, so nothing was missed, but a count of mutants should be read off the logs.
- Refuter, round 4: "other locations" in my draft was false for a user who also has a ward scope. My eight cases held it, but none had a batch at the Main
  Store AND at a ward the user is scoped to.
- Session cd153afa-e381-4ced-bed5-5a92608015e4.
