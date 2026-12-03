# stockmanagement #77, round 1 (2026-11-25, head d029802): DateUtil kept although core and commons-lang3 already did its job

- **PR:** https://github.com/openmrs/openmrs-module-stockmanagement/pull/77, O3-6338 ("Replace Joda Time with java.time"
  at the time), round 1 at head d029802, base master 17bd512.
- **What was missed:** the round proved the java.time port of `DateUtil` correct and posted one test tweak (Cairo to
  Beirut). On 2026-12-01 the ticket's author (wikumChamith) commented that `DateUtil` should not exist, since core's
  `OpenmrsUtil` and commons-lang3 already provide what it does. He rewrote O3-6338 as "Remove DateUtil and the Joda Time
  dependency", and the PR merged that way (53c61bc).
- **Saw it and set it aside, or never noticed it:** never noticed. The ticket said the signatures could stay, and the
  round reviewed the port against that.
- **The rule that should have caught it:** Step 2's "it re-implements something the framework or the codebase already
  provides (... utility)", there since 0.14.0, and "The ticket is evidence, not a spec". Neither was applied to a class
  the ticket told the PR to keep. A sibling ticket in the same epic, O3-6340, said to delete such helpers.
- **Fix attempts, measured** (time-frozen replay of this round, blind runs, pre-registered;
  `artifacts/2026-12-01-ticket-kept-probe/PROTOCOL.md`):
  - Step 2 asking whether DateUtil should exist: 0.45.0 0/5; 0.46.0 as pushed (e8dc0171) 0/5; 0.46.0 without its
    example 0/5.
  - Wordings that ask on a near miss reach 5/5 at Step 2. Ask-only wordings lose the question in Steps 3-4 (full
    rounds 0/3 and 1/3).
  - The surviving wording (E4c, 2/3 full rounds) carries a "should go ... whatever the ticket says" branch. Refuters
    showed that branch can assert a wrong removal: emrapi `MetadataUtil`, which other modules call.
  - Noise checks: stockmanagement #55 (a ticket-prescribed helper the maintainer endorsed) and openmrs-core #6462
    (`CriteriaFunctions`, the `$fn` helper stored criteria call).
  - The choice between the measured wordings went to the owner on 2026-12-02.
- **Session:** 97041762-3f50-4690-b5c8-e7834c409ba3
