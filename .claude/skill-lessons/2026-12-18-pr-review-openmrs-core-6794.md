# openmrs-core #6794 round 5: 5->10 changeset on existing installs set aside, maintainer rejected it
- Same PR, round 5, head 0a0b7ab238. ibacher r4965489790: "It is acceptable to change the default on a new install, not to modify values on existing installations."
- Seen and set aside: round 5 noted the changeset turns a site-chosen 5 (Liberia EMR via Initializer) into 10, called it convention on the log.layout and identifierRegex precedents, and told the user it was release-note material. Nothing was posted.
- Rule that should have caught it: Step 4's question form for an observed side effect ("this changes X, intended?") and the trade-off rule (a fix that takes away what people had). A precedent in the tree shows what was once accepted, not what the current maintainer accepts for existing data. Ask on the PR.
- Knock-on found in round 6: with the changeset removed, new installs get 5 from liquibase-core-data-2.8.x.xml, so the PR's new default reaches no install (posted as a blocker, r4970059230).

# openmrs-core #6794 round 1: asked for a lockout end-time API, maintainer later rejected the public API
- Same PR, round 1 (2026-11-02, head 7c8d61f8d7): my r4442251095 asked "Could core expose when a lock ends...", which the author answered with public `UserService.getAccountLockoutEndTime`. ibacher r4965478772 (12-17): "It's not clear to me why we need this as public API at all?"; the author removed it in 8474a7602a.
- A round's posted ask was reversed by a maintainer. No rule caught it. The ask was a question, as Step 2 wants, but it invited new public API on a maintenance line for module consumers no maintainer had weighed in on. Candidate rule: before suggesting new public API on a 2.x maintenance branch, ask the maintainer whether it is wanted rather than asking the author to add it.

# openmrs-core #6794 round 5: `authenticate` stopped using the shared lockout check, not raised
- Same PR, round 5, head 0a0b7ab238. ibacher r4965448862 (2026-12-17 16:32Z): "Why did we remove `userDao.isLockedOut()` as the central way of checking whether a user is locked out or not? That seems like it should be restored." It was restored.
- Never noticed: the round record says round 5 missed the bypass. The verdict given that day was that nothing needed action before merge. In five replays with 0.50.0, all at medium effort, all five posted that the lockout logic is repeated and two of them asked for the end time to be computed once in the DAO, but none named the call that was removed. In two at max, the effort of the owner's reviews, both named it and asked for it back.
- Rule that should have caught it: Step 2's first wrong-shape bullet has asked, since 0.50.0, for "a central check it now bypasses"; round 5 ran before it, and of the replays, which had it, the five at medium did not name the call and the two at max did.
- Written on 2026-12-24; the round record named this lesson beside the two above, and this file did not hold it.
