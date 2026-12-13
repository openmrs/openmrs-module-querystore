# openmrs-core #6931 round 1 (head 05a6bdcc): a set-aside reason broader than its probe

- PR: https://github.com/openmrs/openmrs-core/pull/6931 (TRUNK-6912, confine complex obs keys to obs.complex_obs_dir).
- Round 1 measured only a rename of obs.complex_obs_dir (complex_obs -> complex_obs_v2) breaking reads of 2.8+ keys,
  then dropped the comment on "the ticket's Fix ('Confine the parsed key to the configured complex obs directory')
  chooses this behaviour". Round 2's whole-PR blind agent found that adding a trailing slash (complex_obs -> complex_obs/)
  breaks the same reads although the files stay in the configured directory, which that reason does not cover. Round 2
  measured it in-process and under jetty:run (head 500 on GET value, GET obs and edit; master 200) and raised it.
- Seen and set aside, not missed: round 1 had the mechanism (string prefix comparison) and never probed a same-directory
  change, so its reason claimed more than its evidence.
- Rule that should have caught it: SKILL.md Step 3, "check each set-aside reason ... as you would the same claim in a
  finding". A reason of the form "the ticket chooses this" needs a probe of the case where the ticket's own words do
  not apply (here the same directory written differently).
- Session 64f3ece5-7500-460a-9ecb-12f48d09460c.

# openmrs-core #6931 round 1 (head 05a6bdcc), found in round 3 (head 6d39892a): a set-aside reasoned from a regex, never run

- PR: https://github.com/openmrs/openmrs-core/pull/6931 (TRUNK-6912).
- Round 1's record set the blank obs.complex_obs_dir case aside with "newKey rejects "" (pattern [\w-./]+), so saving
  fails on both refs". Its probe (ComplexObsKeyProbeTest, scratchpad 458246490979) has no blank-setting case, so the
  line was reasoned from BaseStorageService.newKey's pattern, not run. Rounds 2 and 3 reused it; round 2 re-checked only
  the GP-absent half (Context.checkCoreDataset).
- What actually happens: saveGlobalProperty runs OpenmrsObjectSaveHandler, which trims and turns empty strings into
  NULL, so newKey never sees "". getObsDir() returns null, saves succeed with bare keys (2026/12-09/...), and the head's
  confineToObsDir reads them as complex_obs/2026/... In-JVM (probe3 r11a/r11b) and under jetty:run over REST: head 500
  on GET value, GET obs and edit; master 200. checkCoreDataset re-adds only a missing row, so the NULL persists.
- Seen and set aside on a wrong premise, not missed. Surfaced by the round 3 blind refuter of an unrelated nit (N1).
- Rule that should have caught it: SKILL.md Step 3, "Later rounds reuse a set-aside reason, so check each ... as you would
  the same claim in a finding", and CLAUDE.md "Prefer driving the real code to re-expressing its predicate". A setting's
  set-aside must be probed by saving the value through the service that admins use (REST systemsetting or
  saveGlobalProperty), not by feeding the raw string to the method downstream of it.
- Session 20fb85df-9fc2-47df-846a-5726895586e5.

# openmrs-core #6931 round 2 (head d71ac1b7), found in round 5 (head 6ba8e97b): a set-aside "master is the same" measured on one handler

- PR: https://github.com/openmrs/openmrs-core/pull/6931 (TRUNK-6912).
- Round 2 kept silent on the REST purge gap (REST loads an obs through getObsByUuid before purgeObs, and the head's load
  throws for a rejected key, so the purgeComplexData catch the author added for thread B helps Java callers only) because
  "master is the same for a missing-file obs (q2 base)". q2 used a TextHandler concept, which throws on a missing file.
- Round 5's whole-PR blind agent used an ImageHandler concept: ImageHandler and MediaHandler swallow a missing file
  (ImageHandler.java:94-97, MediaHandler.java:71-73), so master loads an obs whose `..` key has no file and a
  load-then-purge removes it, while the head throws and the row stays (probe5 A/C, head vs master, round 5 record).
- Seen and set aside on an incomplete premise, not missed. Reach is narrow (only rows whose key a client set to a `..`
  path), so it went to the user as a decision rather than onto the PR.
- Rule that should have caught it: SKILL.md Step 3, "check each set-aside reason ... as you would the same claim in a
  finding". A "base behaves the same" reason about a path that dispatches to several implementations (here five
  complex obs handlers) needs one probe per implementation whose failure handling differs.
- Session aa686e86-f6fe-4e0b-8bc9-0b2db1312f16.

# openmrs-core #6931 round 5 (head 6ba8e97b): "ready to merge" reported with an acceptance criterion missed by its words

- PR: https://github.com/openmrs/openmrs-core/pull/6931 (TRUNK-6912), round 5, head 6ba8e97b.
- What was wrong: I told the user the pull request was ready to merge, listing as "yours to decide" a release note for
  complex obs that stop loading. AC2 says existing complex obs keep loading and updating; at this head they do not in
  three measured cases (keys saved since 2.8 under an earlier obs.complex_obs_dir, bare keys master saved while the
  setting was blank, pre-2.8 names starting with a letter and a colon). The user caught it: "Ready to merge when the
  acceptance criteria is not met?"
- Seen and set aside, not missed. Rounds 1 and 2 read the ticket's Fix bullet ("confine to the configured directory") as
  the author having chosen confinement over old-directory keys, and round 5 turned it into a release-note question for
  the user. The author never said so; the rename case was never put to him (rounds 2 and 3 asked only about the
  trailing slash and the blank setting at that head).
- Rule that should have caught it, and existed: SKILL.md Step 2, "a listed acceptance criterion the head misses by its
  words is raised, unless the thread has since settled it: where you read the ticket's purpose as met, ask, naming the
  criterion and what the head does instead, since what the ticket meant is for its author to say." My own reading of
  the ticket is not the thread settling it, and an AC conflict (AC1 against AC2 for old-directory keys) is the
  author's to resolve, so a "ready" verdict cannot stand while it is open.
- Session aa686e86-f6fe-4e0b-8bc9-0b2db1312f16.
