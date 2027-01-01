# openmrs-module-bedmanagement #123 round 5 (head 01d74452): "no caller reaches it" was wrong, and round 6 nearly posted a fix built on it

- PR https://github.com/openmrs/openmrs-module-bedmanagement/pull/123, found in round 6 at head 03177a67 (the lines are the same).
- What was wrong: the new advice dropped the old handler's `getVisitId() != null` check, so it also covers a visit that is saved for the first time
  with a stop time. Round 5's whole-PR agent reported it. The round set it aside because "no caller reaches it". legacyui's visit form does: it moves an
  encounter that holds a bed into a new past visit, and the bed is then freed on the head and stays occupied on the base (core 2.8.8, legacyui 2.2.0,
  default settings, the real form).
- Second effect in round 6: I trusted that reason and drafted a suggestion to put the check back, which would have left those beds occupied. The blind
  checker of the fix broke it before anything was posted. The comment became a question that recommends leaving the check out.
- Seen or not: seen and set aside, on a search that could not find the caller. Its GitHub queries spelled the variable (`"encounter.setVisit"`,
  `"visit.addEncounter"`, `"newVisit.addEncounter"`) and the local one asked for files with `addEncounter(`. The form writes `e.setVisit(visit)` and
  gets its stop time by form binding. Round 1's entry in the same round record already named `VisitFormController.saveVisit` as a caller of the method.
- Rule that should have caught it: Step 4's fact "you can name no caller or subclass that reaches it, after searching the code you can reach", and
  Step 3's "Later rounds reuse a set-aside reason, so check each". What would have worked: list every caller of the changed METHOD (`saveVisit(`), then
  read each one for the state in question, and never search for the state by a variable's name.
- Session 13849aa5-8813-41c1-b54e-d05478817fc2 (round 6).
