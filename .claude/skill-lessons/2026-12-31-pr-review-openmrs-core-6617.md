# openmrs-core #6617 rounds 1 to 3: a setting's unknown value stopped startup on master and no longer does

- PR https://github.com/openmrs/openmrs-core/pull/6617, posted in round 4 at head f08a3bd8ac, review 6568297954.
- What was missed: with cache.type=cluster and a cache.stack the code does not know (k8s, Kubernetes, a file name), master fails at startup, by an
  accidental NullPointerException in the block the PR removes. Every head of the PR starts instead, with the api cache on the udp stack and no log line
  that names the setting. Where multicast is not available its cluster then never forms, which is the symptom the ticket reports.
- Seen or not: never noticed in rounds 1 to 3 of this PR, nor by two whole-PR blind agents (rounds 3 and 4). Round 5 of #6605, the same night as
  round 3 here, wrote down "unknown cache.stack (base NPEs, head fails with a clear message)" for that PR and did not carry it over to this one.
- Rule that should have caught it: Step 3's bullet on settings (each state an installation can hold: unset, blank, changed, spelled differently). It
  does not name "a value the code does not know", which is the state that differed. It was found when round 4's matrix of 15 states held one nonsense value.
- Also: round 3 had one Javadoc corrected ("one port above ...") while the same words stood in two other places the PR adds, a comment and the test
  class's Javadoc. A corrected sentence needs a grep over the PR's own lines in the same round; the rest went out as a nit a round later.
- Session ae863178-2ea3-4f34-8e5a-53d7d3fa5c47.
