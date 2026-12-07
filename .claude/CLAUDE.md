# Answering

- Line 1 is the answer — the name, the number, the yes/no, the choice. Evidence after it, with file
  paths or command output. No preamble, no hedging, no survey of alternatives. Where line 1 is
  genuinely undecidable it says "undecidable because X".
- "Which X should I use" and "will this fix Y" get the concrete pick on the first line, not a
  comparison of the candidates with the pick buried in it.
- A reply to a forum post, an issue comment or a PR thread matches or undercuts the length of what it
  is answering.
- Proposing a fix or a design follows the procedure below. Its rejected shapes, each with its evidence,
  come after the pick on line 1. That list is the evidence for the pick, not a "survey of alternatives".

@proposing-fixes.md

# Verification before claiming

- A grep hit, a plausible hypothesis, or nearby code that looks like it settles the question is a
  LEAD. A finding, a root cause or a doc claim becomes a statement of fact only on executed code,
  test output, or file contents just re-read.
- Re-check every citation against the file before writing or posting it — method name, `file:line`,
  anchor, issue number, ledger entry. A method that does not exist reads exactly like one that does.
- Before defending existing output as correct, name the observation that would prove it wrong and go
  get it. A right answer reached from wrong records is no evidence the records are right.
- **Calibrate an ad-hoc measurement script against a known-good AND a known-bad case before quoting
  its numbers.** The positive control for a zero-hit search is a different gate and does not cover
  this one: what it misses is a script returning plausible NON-zero numbers — the wrong uuid, a
  swallowed HTTP error, a detector matching a diff header. Never `2>/dev/null` in a measurement
  command, and never let a non-zero exit pass unread.
- Prefer driving the real code to re-expressing its predicate in a script at all. A reimplementation
  that is 98% right is wrong in exactly the tail being investigated, and says so in plausible numbers.

# Editing what is already written

- Prose you wrote earlier in the same session is frozen. Revise it only when a failing test, a CI gate
  or a reviewer finding names it, and quote that trigger before editing. Rewriting your own paragraph
  because the second phrasing reads better is not work.
- Anchor an edit on content, never on a line number or a byte offset, so a stale anchor fails loudly
  instead of silently editing the wrong line.
- A destructive discard (`git checkout -- <path>`, `git restore <path>`) is legitimate for undoing a
  mutation probe, and at that moment the file is ALWAYS modified — so "is it modified?" is not the
  question and must not become the rule. The question is whether the path also carries work the probe
  did not put there. `git-restore-backup.sh` copies each modified tracked file aside first and says
  where; read that output, because the loss it exists for is silent and found later.

# Environment

- **Wait on a condition, never on a clock.** A foreground `sleep` is refused by the harness: it costs
  a turn, and takes any real work in the same call down with it. Poll with `Monitor` and an
  until-loop, start long work with `run_in_background`, or do adjacent work and let the completion
  notification wake you. **Except inside a pipeline skill's run** (`resolve-ticket`, `pr-harden`,
  `harden`): its Stop gate refuses a mid-run yield on a background build or a `Monitor`. There, wait
  inside the turn with one foreground until-loop bounded under the tool's timeout, as `pr-harden`'s
  *this session must not busy-wait either* gives it.
- **A wait also fails when what it waits on never started.** An empty run id, a server answering with a
  redirect to its setup page, or a process that never launched reads as "not done yet" forever: check
  it exists before the loop, and give the loop a deadline. `gh-run-wait-guard.py` refuses the run-id
  form (2026-11-20: a loop waited two hours on an empty one).
- macOS `tmp_cleaner` deletes `/tmp` files, the session scratchpad included, left unmodified for 3
  days, every midnight; reading them does not count. A session that runs for days keeps its inputs
  elsewhere (a sweep lost its plans this way, 2026-11-16).
- Apple git's `git grep -E` treats `\b` as matching nothing, with no error (Git 2.39.5): use `-w` or `-P`.
- A wildcard or `!` in `-Dtest=` replaces the pom's surefire includes and excludes, so excluded classes
  run too: a whole-suite run, and its control, take no `-Dtest` (2026-10-09: a master control run that
  way read as red).
- Read an issue with `gh issue view <n> --json title,body,comments`, never `--comments`: off a
  terminal that prints the comments and not the body, so an issue without comments reads as empty and
  one with comments reads as its comments alone (gh 2.87.3, measured 2026-09-23).
- Sessions started after 2026-11-13 17:38 run the Bash tool in bash 5
  (`CLAUDE_CODE_SHELL=/opt/homebrew/opt/bash/bin/bash`, unlinked); the environment's Shell line says
  which. Under bash, zsh's traps don't apply, zsh syntax (`${=var}`, `${(f)…}`) fails, `$pipestatus`
  is empty (use `${PIPESTATUS[0]}`), and `**` recurses only after `shopt -s globstar`; `bash` typed
  by name is still /bin/bash 3.2. Never create `~/.bashrc`: Claude Code's snapshot then adds
  `set -o monitor` to every call, and children leave the process group a timeout kills. After
  installing a formula that depends on bash, run `brew unlink bash` again.
