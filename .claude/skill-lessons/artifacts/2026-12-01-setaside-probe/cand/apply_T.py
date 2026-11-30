"""Apply the candidate text T to a copy of pr-review's SKILL.md. usage: apply_T.py <in> <out>
Each OLD must occur exactly once in <in>; the script refuses otherwise."""
import sys

EDITS = [
    # P1: the same bar for a set-aside reason (Step 3's opening paragraph)
    ("**The same bar applies to thread replies and design answers, not only to findings.**",
     "**The same bar applies to thread replies, design answers and the reasons you set an item aside, not only to findings.**"),
    ("If a reply asserts what the code or framework does, run it before you show, stage or post the reply.",
     "If a reply asserts what the code or framework does, run it before you show, stage or post the reply. Later rounds "
     "reuse a set-aside reason, so check each, yours or an earlier round's, as you would the same claim in a finding: a test "
     "it says pins the item fails with the item's line undone, and a search it cites is read in full. On appointments "
     "#221, two rounds set an item aside on \"no module code ever sets an Appointment voided\", from a "
     "`git grep … | head -20` that had cut both classes that do."),
    # P2: each test the PR adds (Step 3's test-coverage paragraph)
    ("then restore the line: a test that passes either way verifies nothing.",
     "then restore the line: a test that passes either way verifies nothing. Read each test the PR adds the same way: "
     "one that drives none of this module's code (it builds its own library object, even from a module constant) or "
     "compares a result with itself verifies nothing either, so ask for it to drive the module's code or, where the "
     "ticket needs no test, to go (Step 2). On stockmanagement #79, a maintainer asked to drop such a test of the JDK's "
     "own `DecimalFormat`."),
]

src, dst = sys.argv[1], sys.argv[2]
text = open(src, encoding="utf-8").read()
for old, new in EDITS:
    n = text.count(old)
    if n != 1:
        sys.exit(f"refused: {n} occurrences of {old[:60]!r}")
    text = text.replace(old, new)
open(dst, "w", encoding="utf-8").write(text)
print("applied", len(EDITS), "edits")
