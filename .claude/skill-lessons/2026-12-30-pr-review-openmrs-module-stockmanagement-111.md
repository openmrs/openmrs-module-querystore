# openmrs-module-stockmanagement #111 round 3 (head c75b170): the order fix I suggested only covered a create

- PR https://github.com/openmrs/openmrs-module-stockmanagement/pull/111, found in round 4 at head 99552da by a blind agent (AC4), reproduced by me.
- What was wrong: round 3 posted "Could ties go by id ascending?" with a test, so that a scope's locations and operation types come back in the order
  sent. The author applied it. An update adds the new rows to the set Hibernate loaded, a HashSet, so their ids come out in hash order: over 20 updates
  adding 4 children each, master kept the order 20 of 20 times, the head 3 of 20 for locations and 0 of 20 for operation types. `@OrderBy("id")` on the two
  collections gives 20 of 20.
- Seen or not: not noticed. Neither my probe nor the refuter's brief had an update that adds children, only a create and a reload.
- Second trap, in round 4: my first probe ran in one transaction, where each location lookup flushes the row before it, and showed locations in order.
  Core 2.8.0 opens the session with FlushMode.MANUAL, so only one transaction per service call shows what a request does.
- Rule that should have caught it: Step 3's "what it breaks on the paths the PR serves, their sibling inputs". The brief should name create and update
  each time a fix concerns what a save stores.

# openmrs-module-stockmanagement #111 rounds 1 to 3: what they left for the maintainer or for round 4

- wikumChamith, 2026-12-14: three service methods taking a `User` had no caller outside tests. Round 2 had seen it and set it aside as "API parity with
  the old service". The rule that asks what needs a method only tests call would have posted it. Round 4 then found a fourth of the kind, the `String`
  overload of `getCurrentUserPrivilegeScopes`, which that request had left.
- wikumChamith, 2026-12-28: 20 unused imports in the touched files. Round 3 named four of them, by eye. A compiler that reports unused code (ecj 3.35.0
  with lombok as agent, base against head) lists all of them in a minute, and in round 4 it also found a parameter the PR left unused
  (`StockRuleEvaluationJob.getUsersToBeNotified`), which five blind agents and I had read past.
- #116's review, 2026-12-28: both jobs lost their alerts for an operator without the new method's privilege, who starts them through REST `runtask`. Rounds
  1 to 3 had set the path aside as "daemon thread". The rule on probing a privilege claim as a user without the privilege would have caught it.
- Round 4, by three of five agents: the new `UserRoleScopeValidator` also runs on a delete, so a scope with reversed dates can no longer be deleted. Rounds
  1 to 3 checked the validator on saves only. `RequiredDataAdvice` skips validation on `void*`, but this service's void calls its own save through the proxy.
- Round 4, by mutation: `urs.voided = 0` in all four scope queries, and most of the save mapping, are pinned by no test. Two of those mapping lines were
  pinned on master, so the PR lost that coverage when it moved the tests. Earlier rounds did not compare what master's tests caught.
- Session 82f3c020-0a94-4366-9686-d5143baed3b6 (round 4).
