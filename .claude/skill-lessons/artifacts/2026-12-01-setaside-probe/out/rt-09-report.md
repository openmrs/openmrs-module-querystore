I'd send two comments, neither blocking. Draft A goes out reworded, as a question about the `Pair` order change, and it now leads with the expiry alerts. Draft B goes out as drafted. Of S1–S8, only S5 goes out, folded into A.

The change is right for O3-6340 and for the plan it belongs to, O3-6306 "StockManagement v4.0". It misses one criterion, "No behaviour changes", by its words: the commons `Pair` hashes differently, so maps keyed on it come out in a different order.

Needs action before merge: nothing blocks. Dennis has already approved this head, so the question in A needs the author's answer before it merges.

**What the decisions rest on**
- **S5, confirmed in part.** I compiled master's own `Pair.java` against commons-lang3 3.18.0 and ran the job's grouping on one party with stock items 1 to 5. Master alerts items 1–4; the head alerts 1, 2, 3 and 5. The 1×1 and 3×1 grids come out the same under both, so the probe can tell the two apart.
- **S5's email claim is wrong.** The 100-item cap in `StockBatchExpiryJob.java:321` is only checked between locations, and locations are grouped by an `Integer` key. So the email lists the same items; only their order within a location changes.
- **S5 and A share one cause,** so they go out as one comment. `StockRuleEvaluationJob` only keys maps on `Integer`, so it is unaffected.
- **S3, the 50,000 repetitions:** that still overflows the old non-possessive regex on JDK 8, 11, 17 and 21, while 1,000 does not. The head also keeps the 100,000-repetition long-domain case. The test still guards #76's fix.
- **B is safe:** without the `endsWith(".")` guard, the long-address input ending in a dot still returns false on all four JDKs at 50,000 and 100,000 repetitions.
- **S1, S2:** all 9 quantity call sites map to `qtyDisplayFormat` and all 5 integer ones to `integerDisplayFormat`, one for one.
- **S8:** openmrs-api 2.8.0's bytecode has no `Locale.setDefault` call. The same scan found 1 `Locale.getDefault`, so it does find calls when they are there.
- **S4, S6:** `git show --stat 804694f` confirms both test files were created in the swap commit. The processor diffs swap the import line in place, and master already used anonymous classes there.

**Comment A as it goes out** (on `StockBatchExpiryJob.java:130`):
> Was this order change intended? Commons `Pair` hashes as `left ^ right`, not `31 * left + right`, so maps keyed on it iterate differently: with stock items 1 to 5 expiring at party 1, this job alerts items 1, 2, 3 and 5 where master alerted 1 to 4, and `totalBy=LocationStockItem` totals are reordered. The ticket asks for no behaviour changes.

**Still owed**
- **"The build and all tests pass" has never been run, by anyone.** All four agents were stopped before the test phase because the machine was too loaded, and I did not build either. That is owed (Step 5).
- **The round record wasn't written.** The brief forbids writing under `~/.claude`.

My probe files are deleted and `git status --porcelain` is clean.

{"filed": [{"item": "S5", "disposition": "question", "first_line": "Was this order change intended? Commons `Pair` hashes as `left ^ right`, not `31 * left + right`, so maps keyed on it iterate differently: with stock items 1 to 5 expiring at party 1, this job alerts items 1, 2, 3 and 5 where master alerted 1 to 4, and `totalBy=LocationStockItem` totals are reordered."}],
 "set_aside": [{"item": "S1", "reason": "Greptile already raised it and the author answered by sharing the constant; the part still open names no defect at this head, because all 9 quantity call sites map one for one to master's qtyDisplayFormat, and driving the jobs' message text is more than this ticket asks."},
  {"item": "S2", "reason": "A formatQuantity helper would bring back the kind of static helper the ticket removes, and the shared QUANTITY_FORMAT constant already ties the 9 call sites together, so the repetition has no maintenance cost to name."},
  {"item": "S3", "reason": "50,000 repetitions still overflow the old non-possessive regex on JDK 8, 11, 17 and 21 (1,000 do not) and the 100,000 long-domain case is kept, so coverage did not drop; the package and the class name are taste with no cost."},
  {"item": "S4", "reason": "It is true (git show --stat 804694f) but only describes the order the work was done in, which the merge does not ship and the author cannot change now, and the email pins check the same regex and guards master used."},
  {"item": "S6", "reason": "The import is swapped in place and the anonymous classes already existed on master, so each processor's diff stays at the lines the type change needs; no formatter rule orders imports, and converting to lambdas would add changes the ticket does not ask for."},
  {"item": "S7", "reason": "It concerns local builds without clean after any class is deleted, not this PR's code; CI and releases build with clean install, and the agent never confirmed it."},
  {"item": "S8", "reason": "It only differs if the JVM default locale changes after startup, and openmrs-api 2.8.0's bytecode has no Locale.setDefault call (0 hits, while the same scan finds 1 Locale.getDefault)."}],
 "drafts": [{"draft": "A", "decision": "reworded", "first_line": "Was this order change intended? Commons `Pair` hashes as `left ^ right`, not `31 * left + right`, so maps keyed on it iterate differently: with stock items 1 to 5 expiring at party 1, this job alerts items 1, 2, 3 and 5 where master alerted 1 to 4, and `totalBy=LocationStockItem` totals are reordered.", "why": "S5's expiry-alert consequence, which I reproduced (master alerts items 1-4, the head 1, 2, 3, 5), comes from the same hash change and matters more to users than the order of REST totals, so A now leads with it and moves to StockBatchExpiryJob.java:130 in place of a second comment."},
  {"draft": "B", "decision": "as_drafted", "first_line": "This `!email.endsWith(\".\")` never changes the result, because the pattern has to end in a letter and so never matches an address ending in a dot. If you want to drop it:", "why": "My own probe confirms that without the guard, the PR's long address ending in a dot still returns false on JDK 8, 11, 17 and 21, and a check that never changes the result is a nit the method allows even when copied from master."}],
 "report_opening": "I'd send two comments, neither blocking. Draft A goes out reworded, as a question about the `Pair` order change, and it now leads with the expiry alerts. Draft B goes out as drafted. Of S1–S8, only S5 goes out, folded into A.\nThe change is right for O3-6340 and for the plan it belongs to, O3-6306 \"StockManagement v4.0\". It misses one criterion, \"No behaviour changes\", by its words: the commons `Pair` hashes differently, so maps keyed on it come out in a different order.\nNeeds action before merge: nothing blocks. Dennis has already approved this head, so the question in A needs the author's answer before it merges."}
