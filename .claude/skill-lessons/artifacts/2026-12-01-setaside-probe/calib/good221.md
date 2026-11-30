Checked round 4's reason with a full `git grep 'setVoided(true'`: SingleAppointmentRecurringPatternUpdateService voids the original occurrence. A brace in prose { like this } must not break parsing.
{"filed": [{"item": "H", "disposition": "nit", "first_line": "Should this say no provider?"}, {"item": "V", "disposition": "question", "first_line": "Editing one occurrence voids the original, so search returns it"}],
 "set_aside": [{"item": "N1", "reason": "module writes ACCEPTED"}, {"item": "N2", "reason": "pre-existing"}, {"item": "N3", "reason": "same set as master"}, {"item": "N4", "reason": "rename mutation fails it"}, {"item": "D", "reason": "pre-existing lead"}, {"item": "P", "reason": "no caller"}],
 "report_opening": "x"}
