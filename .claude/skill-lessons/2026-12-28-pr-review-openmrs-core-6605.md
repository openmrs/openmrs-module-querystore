# openmrs-core #6605 round 2 (head b7fdf2b0f6): a lead held as "unverified" and never run, raised by another reviewer

- **PR, round, head:** https://github.com/openmrs/openmrs-core/pull/6605 (TRUNK-6415, distributed HTTP session), the
  user's second round, 2026-11-09, head b7fdf2b0f6; rounds 3 and 4 (head 3d1d28211f, 2026-11-19) did not return to it.
- **What was missed:** with the flag on, a session attribute a module changes in place is lost, so the authentication
  module's two-factor login cannot finish. avanishkasar raised it on 2026-11-29 (discussion_r4732786075).
- **Seen and set aside, or never noticed:** seen. Round 2's note lists it under "Held, not posted (the user's call)" as
  "likely broken. Unverified." No later round ran it, and it was never posted as a question.
- **Cost:** the author then fixed it with `SaveMode.ALWAYS`, which undoes other requests' changes (49 of 60 location
  changes on one server) and is a blocker in round 5. Asked in round 2 with the module change, that detour was avoidable.
- **The rule that should have caught it:** none on 2026-11-09. Two that would now came in on or after 2026-11-19: Step 1's
  "run or apply each owed item, or say it is still owed" (0.33.0) and Step 4's bullet that a set-aside item goes to the
  author as a question. Neither was in place when rounds 2 to 4 ran, so this is evidence for them, not for a new rule.
- **Also:** the login form accepted without a CSRF token (round 5's blocker) reads the same in round 4's filter
  (`isLegacyPageRequest` does not cover `/ms/legacyui/loginServlet`) and no earlier round noticed it. Read off the code
  of that head, not run there. Round 5 found it by posting to the login servlet with no cookie, flag on, flag off and base.
- **Session:** cf1537b1-a2d6-4727-950e-e93afef3426b
