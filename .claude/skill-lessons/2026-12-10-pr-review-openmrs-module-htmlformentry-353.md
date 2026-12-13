# htmlformentry #353 round 1 (head 53c3bbcaed), session d2f7ee7c-1c6c-4248-9e01-9e257ebfa6cc
- Posted (r4871415162, via the user's submitted staged review): asked for rollbackFor = BadFormDesignException.class on both reprocessArchivedForm overloads. The author answered with Exception.class, arguing it "also covers any other checked exception after partial writes", and pushed it (9a023803). Measured afterwards (Pr353RearchiveProbeTest): with htmlformentry.archiveHtmlForms on, FormSubmissionController.handleFormSubmission:106-133 runs every action's handleSubmission in a finally block and then rethrows the checked FileNotFoundException from a failed re-archive write, so head, base and the narrow rule commit the form's patient change with no encounter (with a caller transaction too, riding its commit); Exception.class rolls it back. My suggestion was the worse one.
- Never noticed (not seen and set aside): the round enumerated reprocess's checked exceptions (deserialize, parse-time BFDE, "no parameters", applyActions, a sneaky Groovy throw) and four blind refuters did the same; none read handleFormSubmission's archive branch. The narrow rule won on a measured cost (a caller-held transaction doomed by any checked failure) against a gain judged moot, without the case that made the gain real.
- Rule that should have caught it: proposing-fixes "Measure, don't argue" over every case, here every throw site of a checked exception on the path ordered against the writes before it, read top to bottom per Step 3's "read the enclosing method ... name the branch your path actually takes" (the archive branch is taken whenever archiving is on, which every site with archives to reprocess has). A narrower-than-the-author's rollback rule needs that list before it is suggested.

# Round 1 at 53c3bbca missed writes made before applyActions (found 2026-12-10 19:0x, head 9a023803)
- PR openmrs/openmrs-module-htmlformentry#353, HTML-899. AC 1: "A save that throws anywhere in applyActions ...
  leaves no changes in the database". Round 1 and its ac1 agent checked only writes inside applyActions.
- Missed: RelationshipSubmissionElement.handleSubmission:372 saves the relationship through PersonService in its own
  transaction during handleFormSubmission, before applyActions, and that commit also flushes a patient-tag edit made
  before it. Measured (run-fix12, R0-R3): after a failed save the encounter is rolled back but the relationship and the
  gender edit stay committed, base and head alike. fixref5 pointed at line 372 (for the reprocess path, unrun); the
  normal-path probe came from following it.
- Never noticed in round 1, not set aside. Rule that should have caught it: Step 2's "read each guarantee as the
  general statement it is" plus Step 3's "the same defect, where the PR didn't look": list every write the save path
  makes, from the controller's first service call to the last, not only those inside the method the PR wraps.
- Session d2f7ee7c-1c6c-4248-9e01-9e257ebfa6cc.

# Held back a verified nit from a round that posts (draft reply to r4874459635, head 9a023803, 2026-12-10 19:1x)
- PR openmrs/openmrs-module-htmlformentry#353. The author's new test asserts an encounter count that cannot change
  (HtmlFormEntryServiceTest:173: the BadFormDesignException comes from FormEntrySession.applyActions:498-502, before
  any write). I verified it, then kept it out of the drafted reply "to keep it to one ask" and only listed it for the
  user as optional. The user asked whether we should approve and merge with an assertion that cannot fail.
- Seen and set aside, wrongly. Rule that should have caught it: Step 4's nit bullet ("in a round that posts other
  comments, a verified one goes out with them") together with "A second ask gets its own comment if it stands as a
  finding": the one-ask limit is per comment, so the nit gets its own inline comment beside the reply, not a footnote
  to the user.
- Session d2f7ee7c-1c6c-4248-9e01-9e257ebfa6cc.

# Showed a fix recommendation before its refuter reported, and it changed (2026-12-10 19:28, head 9a023803)
- PR openmrs/openmrs-module-htmlformentry#353. Asked whether to merge with an assertion that cannot fail, I answered
  "ask Cosmin to drop that line" while the blind agent on that comment was still running, reasoning that an answer to the
  user is not the comment. The agent then found the comment's "before anything is saved" false (my own run-fix13 output
  showed the base committing the form XML) and a better ask (throw from a postSubmissionAction, after saveEncounter, so
  the count can fail). The user had meanwhile said "post it", so the changed ask had to go back to them.
- Rules that should have held: SKILL.md Step 3 "a fix you recommend ... goes to a blind agent ... before you show,
  stage or post it" (an answer to the user that names the fix is showing it), and "re-read every claim against the
  facts you already gathered" (the false clause contradicted output I had printed minutes earlier).
- Session d2f7ee7c-1c6c-4248-9e01-9e257ebfa6cc.

# Stated a pre-existing defect's reach from one form mode (round 2 report, corrected in round 3)
- PR openmrs/openmrs-module-htmlformentry#353. Round 2 (head 9a023803) told the user, not the PR, that a
  `<relationship>` tag committing its relationship before applyActions "falls outside AC 1's list" (obs, orders,
  programs or encounter fields). Round 3's AC 1 blind agent (head 9d3e9793) showed that in EDIT mode the
  relationship save's own transaction also flushes the encounter's edited location and date, which AC 1 names; I
  reproduced it on base and head (run-r3-ac1: with the tag both commit; without it the head commits nothing).
- Saw the defect and stated its reach wrong: my R0-R3 probes ran ENTER mode only, and I generalised from that mode.
- Rule that should have caught it: Step 3's "data that takes each branch" comes closest; nothing says to measure a
  pre-existing defect's reach in each mode the code serves (ENTER and EDIT here) before saying which criterion it
  breaks.
- Session d2f7ee7c-1c6c-4248-9e01-9e257ebfa6cc.
