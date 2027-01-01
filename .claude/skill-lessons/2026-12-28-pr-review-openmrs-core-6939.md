# openmrs-core #6939 round 1 (head da6cd1cd): another reviewer's question set aside on a reason nobody ran

- **PR, round, head:** https://github.com/openmrs/openmrs-core/pull/6939 (TRUNK-6915, 2.9.x), round 1, 2026-12-17, head
  da6cd1cd. Found in round 2, 2026-12-28, head c848c4ad41.
- **What was missed:** ending a visit and changing its patient in one save skips the overlap check. solomonfortune had
  asked whether that needs a guard; round 1 set it aside with "base rule has no patient check either; REST removes patient
  from updatable properties ... Not mine to duplicate". Both halves mislead. On 2.9.x the exemption is never taken for a
  loaded visit, so the check runs and refuses the save: base 422, head 200 with the overlap stored, over a FHIR Encounter
  PUT, a path the note does not mention. Unvoiding in the same save is the same gap, over REST (base 400, head 200).
- **Seen and set aside, or never noticed:** seen, and set aside from reading the base's condition. No run compared base and
  head for that case.
- **Cost:** the author answered "already the case before this PR, not a new gap" the same day, and it stood for 11 days.
- **The rule that should have caught it:** Step 3, "the same bar applies to ... the reasons you set an item aside". A
  set-aside of the form "the base does the same" needs the base run on the path a request takes, not the base's code read.
- **Also, a fix that needed its refuter:** round 2's drafted single method (a second Hibernate session on the same
  connection) passed 113 tests on 2.9.x and 121 on master, and three modules' requests on a real server, and still left a
  never-saved patient in the shared second-level cache after a rollback. Only the blind refuter found it.
- **Session:** 1b225dd1-b531-4eb2-80ee-91d53d964923
- **Where the reason came from:** the master twin's record. #6930 round 1 (2026-12-11, head 189ad5318e) had already set the
  case aside with "REST forbids patient updates; TRUNK-6278's rule is the same", also without a run, and #6939's round 1
  wrote the same reason six days later.
