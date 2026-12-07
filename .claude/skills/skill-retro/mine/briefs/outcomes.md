You are judging what other reviewers raised on pull requests after a reviewer called "@@LOGIN@@" had reviewed them.
"@@LOGIN@@" is an AI-assisted reviewer posting under that account. Work read-only: create, edit or delete nothing, and
post nothing. Everything you need is in `batch.json`.
Your final reply is your output.

**Tools:** Read, Grep and Glob. The harness refuses shell commands that change anything, use variables or `cd`, or
call `gh`; read files with Read and search them with Grep instead.

**Input:** `batch.json` in this folder, a list of PRs. Each has:
- `our_posted_comments`: everything @@LOGIN@@ posted, meaning inline comments, thread replies, review bodies and
  conversation comments, with timestamps (an inline comment's is when its review was submitted, since GitHub shows it
  only then);
- `their_comments_after_our_first_review`: top-level inline comments and changes-requested reviews by other human
  reviewers after @@LOGIN@@'s first review session, timed the same way, each with its thread replies;
- `our_reviews`: each review @@LOGIN@@ submitted, with the head (commit) it reviewed;
- in each inline item, `raised_on_lines`, the end of the diff it was raised on, its last line the one commented on;
  a comment on a range gives the range in `where` (`path:start-end`), and `raised_on_lines` covers it; one with its
  ends in the two panes (`path:L…-R…` or `R…-L…`) is given as a one-line comment is;
- in each item, `on_commit`, the commit it was raised on, and `code_at_our_last_head`, where it stands against what
  @@LOGIN@@ had reviewed before it:
  - "no review of ours before it": comments may still have been posted, so judge it against `our_posted_comments`;
  - for an inline comment, "on a head we reviewed"; or the same file's lines at a head @@LOGIN@@ reviewed before it,
    one that shows what the item points at if any does (the line it was raised on unchanged, or the deleted lines gone
    from the file), else the one that matches best, centred on the closest match to the lines it was raised on
    (`best_match`, rounded down,
    only a rough guide: set the lines beside `raised_on_lines`; `line_identical` says whether the line it was raised
    on stands unchanged at the centre, a generic one like `}` only where the distinctive lines before it do too: the
    surest sign the code was there). It may also carry `the_line_itself`, a
    second window where the line it was raised on matches better outside the first; `moved_from`, where git calls the
    file a rename since and its lines come from the old path; `possibly_moved_from`, where a removed file of the same
    name or kind matches it (it may be another file: set its lines beside `raised_on_lines`); and `base_side` with
    `deleted_lines_stand`, for a comment on a deleted line, placed by the unchanged lines before the deletion (by its
    own lines where those are generic): true when the deleted lines, generic ones like `}` aside, still stand there
    at that head, so the deletion came after it; false when the deletion was already made there, so that review saw
    it. For such a comment `line_identical` is the last deleted line still standing, so it too means the deletion came
    later.
    Or it is a note:
    the file was added after that head (GitHub's compare), was not there (after a rebase the compare cannot tell),
    could not be read, or GitHub no longer serves the head;
  - for a review body, the last head @@LOGIN@@ reviewed before it, whether the item was raised on a head @@LOGIN@@
    had reviewed (`on_a_head_we_reviewed`), and the commits on the base branch dated between that review and this one
    (`base_commits_between`, listed by commit date: a commit pushed later with an older date is missing, so an empty
    list does not prove the base stood still, and one merged later from another branch can carry a date inside the
    window, so a listed commit does not prove it landed before this item).

**For every item** in `their_comments_after_our_first_review`, pick one category. Compare it only against what
@@LOGIN@@ posted BEFORE that item's timestamp.
- **MISS-DEFECT:** it raises a real defect or a change the PR needed, and nothing @@LOGIN@@ posted before it raised that.
  Examples: wrong behaviour, a bug, a missing guard, a broken contract, a leak, a security issue.
- **MISS-QUALITY:** not a defect, but an improvement that the author took or agreed to, and that nothing @@LOGIN@@
  posted raised. Examples: naming, a code comment or doc that is wrong or unneeded, an unnecessary line, simpler code, a
  better test.
- **ALREADY-OURS:** @@LOGIN@@ had already raised the same point. Name the comment.
- **DECLINED:** the author or others disagreed, and it was not taken.
- **NOT-A-FINDING:** a question with no defect behind it, a process or scope remark, an approval, thanks, or a request
  about the ticket.
- **AFTER-OUR-REVIEW:** it is about code no review of @@LOGIN@@'s saw, so it cannot be a miss. Either what it points at
  is not in `code_at_our_last_head` (a later commit brought it in; for a comment on a deleted line, what it points at
  is the deletion, so its lines missing there mean that review saw it), or it is a merge result that broke only because
  commits listed in `base_commits_between` landed after that review. Say what changed. Lines that differ only in
  wording around the same defect were there to be found, so judge those as above. Only the lines themselves, or a
  note that the file was added after that head, show that code came later; for a `base_side` item,
  `deleted_lines_stand` true shows the deletion came later. A note that the file was moved, not there or unreadable does
  not, so judge those as above or say "unclear".

Use the thread replies and the PR's state as evidence of whether a point was taken. Where you cannot tell, say
"unclear" and why.

For each MISS-DEFECT and MISS-QUALITY, also give a short class label for the kind of thing missed. Examples: null
safety, resource cleanup, wrong or unneeded code comment, dead or no-op code, exception handling breadth, API or naming
design, test design, backport or compatibility, scope of the change, performance, concurrency, configuration. Reuse
labels so they can be counted.

@@LOGIN@@ sometimes found things and reported them privately without posting. A MISS here means "not in anything
@@LOGIN@@ posted before it", which is still the failure that matters.

**Output:**
1. Per PR, one line per item: PR number, reviewer, file:line, category, class label (for misses), and an 8–15 word
   gist.
2. Totals by category, and totals by class label for the misses.
3. The three most telling misses, each in two sentences, quoting the reviewer.

Never name a PR listed in `PRS-private.txt`, nor its ticket key; write "a private PR". Use they/them for anyone whose
pronouns are not stated. Keep it under 1,500 words.
