# openmrs-core #6971 rounds 1 to 3: the new tests commit the admin's login, and another test breaks when it runs next

- PR https://github.com/openmrs/openmrs-core/pull/6971, found in round 4 at head 989271d6. No reviewer raised it and nothing posted was wrong. It cost the user a finding for three rounds.
- What was missed: the PR's tests marked `@Transactional(propagation = NOT_SUPPORTED)` commit the login that the base setup makes (user 1, `lastLoginTimestamp`). AutoRetireUsersTaskTest uses that user
  as one who never logged in, and fails when it runs next. Only the class order hides it: in the CI logs `aop` runs first on all 195 legs, and on ubuntu one other class resets the data in between.
- Seen or not: seen and set aside. Round 3 dumped the committed rows and wrote "only login and JobRunr timestamps differ", without asking who reads the login. Round 4's own dump then missed it, because
  the probe that dumped the rows logged in itself, so its clean control had the row too. A blind agent reported the row, with "nothing breaks today"; putting the row back after every test of the
  whole suite showed the one test that reads it.
- Rule that should have caught it: Step 3's control arm ("fails where it should") covers the dump probe. None says to run the rest of the suite after a new test class that commits, or to ask
  who reads each row a dump calls a harmless difference.

# openmrs-core #6971 round 4: my first fix for it passed five kinds of run and was wrong in another method order

- Not posted. The drafted suggestion, `deleteAllData()` in the test class's cleanup, passed alone, before and after other classes, with one test first and last in its class, in the whole `api` suite
  and on JDK 8. In MethodName order 4 of 12 tests fail, and 8 of 25 random orders fail: after a transactional test no Hibernate session stays bound, so the next test reloads the data without one.
- Found by my own MethodName run of the exact suggestion and, at the same time, by its blind refuter, whose brief asked for other method orders. JUnit's default order is fixed, so repeating it proves
  nothing about another.
- What would have caught it sooner: run a suggested change to test setup or cleanup in MethodName and some 25 Random orders (`junit.jupiter.testmethod.order.default`,
  `junit.jupiter.execution.order.random.seed`) before drafting its comment.
- Also missed until then: the tree's own pattern. `git grep TestTransaction` finds it in three test classes, one of them by the maintainer who wrote the code this PR repairs. Step 2's "`git grep` for how
  this class of problem was already solved in the tree" covers fixes a reviewer recommends as much as the PR's own.
- Session 14d12293-587c-4aee-880a-1143f4ac543d (round 4), both entries.
