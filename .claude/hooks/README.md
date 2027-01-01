# Hooks

The hooks this pipeline registers. They are SEPARATE copies from the ones the skills carry —
`~/.claude/hooks/` is what `settings.json` points at, and a skill push alone leaves the registered
gate running old logic, which is why `skill-retro` Step 6 requires `cmp` across both.

- `harden-cycle-gate.sh` — Stop hook. Enforces `harden`'s termination contract (Phase 1 converges,
  then one Phase 2 pass) and refuses an unattended yield with an agent outstanding. An entry written
  before 0.34.0 carries neither a run id nor a verdict and is still held to the zero-edit rule it
  was written under.
  Also carried in `.claude/skills/harden/`.
- `pr-harden-gate.sh` — Stop hook. Same, for `pr-harden`'s phase/blocking contract. Also carried in
  `.claude/skills/pr-harden/`.
- `unchecked-items-gate.py` — Stop hook. Enforces `proposing-fixes.md`'s "Nothing checkable stays unchecked": a final
  reply whose heading or bold label says unchecked, unverified or not (yet) checked must give every item under it one of
  three reasons, in these words: "needs the implementation", "needs your decision" or "needs access". Added 2026-11-02,
  after a proposal listed two items it could have checked and did not. It checks that a reason is GIVEN, never that it
  is true. It blocks once per stop (`stop_hook_active` allows) and allows on any read failure, because a Stop hook that
  fails closed traps every session. The gate's own name, and a label already giving the reason for its one item, are
  not open-item labels. Of its 57 blocks from 2026-11-02, when it was added, to 2026-11-20 14:40 UTC, 25 were on replies
  that listed no open item of their own; those two rules pass 2. Wording rules for the rest (quoted mentions,
  review-checklist categories, numbered lesson titles) each let a real list written the same way through, so they
  still block. No skill-side copy.
- `gh-run-wait-guard.py` — PreToolUse(Bash). Refuses a loop that waits on a GitHub Actions run id `gh run list` looked
  up without checking it found one: an empty id never reaches `completed`, so the wait never ends (two hours on
  2026-11-20; the same stall on 11-05 and 11-17). Of the 40 commands from 2026-09-28 to 2026-11-20 15:00 UTC that looked
  a run id up and polled it, it refuses the 21 with that shape, the three stalls among them, and leaves the 19 that
  guard the id, bound the loop or poll once. A loop that waits for `gh run list` to return a run, with no deadline, is
  outside it: 8 of the 40 had one, none measured stalling. No skill-side copy.
- `no-subagent-model-override.sh` — PreToolUse(Agent). Refuses an `Agent` call that sets an explicit
  `model`, so a running session cannot downgrade a subagent per call — `harden` and `pr-harden` both
  carry the matching rule, and until 2026-09-02 `pr-harden` named a cheaper agent as the remedy for a
  429. Like the backup hook it has no skill-side copy. Read its header before trusting it: it guards
  the per-call parameter only, and an agent definition's `model:` frontmatter, a configured default
  subagent model, and the session's own `--model` all outrank the session model without producing a
  call for it to refuse.
- `pipeline-rm-shape.py` — PreToolUse(Bash). Refuses, in an unattended session only, the `rm`
  shapes that reach Claude Code's `dangerousRemoval` circuit breaker, and hands back the rewrite. That
  breaker is declared `bypassImmune`, so it raises a prompt an unattended run cannot answer:
  `--dangerously-skip-permissions` does not clear it, a permission rule may not auto-allow it, and a
  hook answering `allow` does not clear it either — all three measured 2026-09-13, after ticket 409's
  session stalled on one. A hook `deny` IS honoured ahead of it, which is why this refuses rather than
  permits. It matches an rm argument ending in a glob (the predicate three of the breaker's four
  branches share) plus the working directory, its ancestors, critical paths and worktree roots (the
  fourth); it deliberately does NOT reimplement those branches' internals. "Unattended" is a worktree
  cwd OR pool-run's `CLAUDE_PIPELINE_SESSION` / `CLAUDE_PIPELINE_SLOT` in the environment, which hooks
  inherit — the path alone missed `/skill-retro` and the health probe, which the driver runs outside
  any worktree. `pool-run` sets the stamp in `Session.__init__`, so the two move together. Read its
  header before widening it. No skill-side copy.
- `git-restore-backup.sh` — PreToolUse(Bash). Copies modified tracked files aside before a
  `git checkout -- <path>` / `git restore <path>` runs. Vendored here 2026-08-27; it had existed only on
  one machine, which is what `21b0e7e` fixed for two skills. It has no skill-side copy.
- `review-guards.py` — PreToolUse(Bash), in a session whose transcript shows pr-review or pr-review-short launched in
  it, and in a subagent whose own transcript does, and no other.
  Refuses an OpenMRS server started with no data directory of its own, which logs to `~/.OpenMRS/openmrs.log` and rolls
  it: on 2026-12-12 a review's copy of a standalone did, and the user's `openmrs.1.log` was lost. It reads a standalone
  as the standalone's own code does: the runtime properties named after its WAR, taken from the folder the command
  runs in, else from where `<WAR>_RUNTIME_PROPERTIES_FILE` points, else from `<user.home>/.OpenMRS/`, and read as
  `java.util.Properties` reads them. A standalone counts unless their `vm_arguments`, or a `JAVA_TOOL_OPTIONS`,
  `JDK_JAVA_OPTIONS` or `_JAVA_OPTIONS` the command passes on, names the directory or `user.home`, since a `-D` on the
  launcher does not reach the server JVM it starts; so does its server class started by `java` itself, unless its JVM
  options or those variables name one; either counts, whatever they give, where it would read the user's own
  `~/.OpenMRS` file; and a Maven `jetty`, `cargo` or Tomcat plugin goal that starts a server in an OpenMRS project,
  unless that run's arguments, the `MAVEN_OPTS`, `MAVEN_ARGS` or Java option variables it gets, or its nearest `.mvn/`
  name the directory or `user.home` (a `maven.config` line opening with `#` is a comment there; `MAVEN_ARGS` only where
  that Maven reads it: `mvn`, or an `mvnw` pinning Maven 3.9 or later); a blank directory names none, as core reads
  it, while any `user.home` names its `.OpenMRS`. And refuses an install or deploy phase, a goal of Maven's
  install or deploy plugin (`install-file` and `deploy-file` included) or the OpenMRS SDK's `build`, whose run names no
  `maven.repo.local` or `user.home` in those places nor takes, with its first `-s` or `-gs`, a settings file whose
  `localRepository` is neither commented out nor blank (one it cannot read, missing or written by the same command,
  names none), which puts a PR head's SNAPSHOT where later builds resolve it. Another plugin's goal of such a name
  (`openmrs-sdk:deploy`) is none,
  and an install or deploy phase that sets `maven.install.skip` true passes. And refuses a Maven build or test run (a
  phase from compile on, or a surefire or failsafe goal) in an OpenMRS project that names no data directory or
  `user.home` where a test JVM it forks gets it: its arguments, `MAVEN_ARGS` where its Maven reads it, the nearest
  `.mvn/maven.config` or a Java option variable, and not `MAVEN_OPTS` or `jvm.config`, which a forked surefire 3.2.5
  test did not see (2026-12-24). Builds and test runs with no flag rolled `~/.OpenMRS/openmrs.log` on 2026-11-02,
  2026-11-03, 2026-11-10 and 2026-11-24, as the header relays it. Replayed on 2026-12-25 over the review commands since
  2026-11-22, when pr-review's build bullet first asked for the data directory, it would have refused at most 80 of the
  881 commands it could read as builds, in at most 14 of 127 sessions, their subagents' commands not counted, taking a
  project since removed as an OpenMRS one. A Maven run with a goal that is wholly an
  unquoted substitution's output is let through: that output may name the repository or the data directory. It reads a
  script a shell runs as commands, as a heredoc earlier in the command wrote it or else from disk, and a word as written
  where the shell would expand it further (`${NAME:-x}`, braces, globs, `$'...'` and `$"..."` strings, process
  substitution, arithmetic); its header lists what it does not see. Servers that Tomcat's scripts, Docker or the OpenMRS
  SDK start are not covered, though reviews start all three, nor is a `jetty:run-forked` one.
  Servers outside a review are left alone, with the measurement in its header. Read the header before widening it.
  No skill-side copy.
- `review-anchor-check.py` — PreToolUse(Bash). Before a `gh api …/pulls/<n>/reviews` post whose `--input` it can read (a
  file, a heredoc that wrote it, or stdin from either), checks each inline comment's path and lines against the PR's
  diff hunks from `gh api …/files`, and refuses a post with an anchor outside them, naming each: GitHub refuses the
  whole review for one ("Line could not be resolved", HTTP 422), as it did on 2026-12-13 for a renamed file's lines. The
  hunks are those of the PR's current head: a payload's `commit_id` is not read. The files request resolves
  `{owner}/{repo}` as the post does, with any `GH_REPO` the command gives the post. A post to a host other than the one
  the files request goes to (by its address, `--hostname` or a `GH_HOST` it sets) is not checked, and when GitHub's list
  stops at its cap of 3,000 files, a comment on a file missing from it is not refused. A file with no patch (binary, too
  large, or renamed with no change) is not checked, and neither is a payload the command writes before the post in a way
  the hook cannot read, the rules for which are in its header: of the 647 review posts in this machine's session
  transcripts on 2026-12-23, blind runs' aside, that left 103 unchecked, 98 of them after a `python3` run, the way
  `posting.md` had a payload built. Calibrated 2026-12-22 on 17 public PRs: the 88 comments GitHub had accepted on their
  current heads, on files with a patch, pass (76 more, on files GitHub gives no patch for, were not checked), and each
  shifted (88) or cross-hunk (43) anchor made from them is refused, as is the one old-path anchor the sample allowed.
  Lets the post through when `gh` fails or takes longer than `REVIEW_ANCHOR_CHECK_TIMEOUT` (30 s by default, shared by
  the command's posts). Before that, it refuses a write of text to a pull request or an issue (a `gh api` POST, PATCH
  or PUT to a PR's or an issue's endpoints, a graphql mutation or a graphql query in a file, a `gh pr` or `gh issue`
  comment, review, edit, create or close, or a `gh pr merge`) whose text names a PR on the private list
  (`~/.claude/skill-lessons/confidential/PRS`) or that PR's key; on the listed PR itself only its key counts, and a
  bare `#n` only where the write goes to that PR's repository or to one it cannot tell. A text holding `$` or a
  backquote is also read in the whole command, with each file a substitution in it names; a file whose name a loop's
  variable gives is read as each file the name could be, and, as the --input or --body-file (else the first @file), in
  the whole command; and a command it cannot split into words is read whole, with the files it posts. A payload the
  command writes in a way the hook cannot read is looked for in the whole command too, less the addresses the command's
  own writes go to, and in the file as it is now. Three measurement runs drafted such a post on 2026-12-22.
  Its header lists the spellings and what it does not see. No skill-side copy.
- `round-record-after-compact.py` — SessionStart, matcher `compact`. After a compaction, prints back the last entry of
  the pr-review round record (`~/.claude/pr-review-rounds/`) the session appended to last with `>>`, so the session
  resumes from the record (an append a comment or a heredoc's body only quotes is none, a heredoc's word opening with
  a letter, _, a quote or a backslash, and one a quoted string holds counts); an entry over 8,000 characters is printed
  as its first 2,000 and its newest part, from a dated `#` or `##` line in its last 6,000. Silent when the session
  appended to none. No skill-side copy.
- `kill-session-scratchpad-procs.sh` — SessionEnd. Stops the processes a session left running out of a scratchpad (a
  throwaway mysqld, mariadbd, Tomcat or llama-server) when the user leaves it (`/exit` or logout), clears it, or closes
  an interactive session's terminal, and never at a headless run's end, which pool-run and blind-run resume. A process
  is the session's by `/<session id>/scratchpad` in its command line, the layout scratchpads had until December, or by a
  scratchpad in its command line and the session's `CLAUDE_CODE_SESSION_ID` in its environment, or, where macOS hides
  that environment, by the session's own `scratchpad_dir` in its command line, whoever started it. A `claude` process, a
  blind-run and a pool-run are never stopped themselves. Its header gives the end reasons as measured, and what it
  cannot stop. Logs to `~/.claude/logs/`. No skill-side copy.

Registration lives in the user's own `~/.claude/settings.json` (`Stop` for the two gates and the unchecked-items gate,
`PreToolUse` matcher `Bash` for the rm-shape guard, the backup, the run-wait guard, the review guards and the anchor
check, whose `gh` call needs a registration timeout above its own 30 s, matcher `Agent` for the model guard,
`SessionStart` matcher `compact` for the round-record hook, and `SessionEnd` for the cleanup hook, whose 5 s wait, with
the `ps` calls around it, needs a registration timeout above 5 s) and is not vendored — it is user configuration, not
pipeline code.

Tests: `bash .claude/skills/harden/gate-test.sh .claude/hooks/harden-cycle-gate.sh` and the pr-harden
equivalent (either path form works; the harness resolves it and exits 2 on a hook it cannot find).
`bash ~/.claude/hooks/pipeline-rm-shape-test.sh` covers the rm-shape guard; its cases are shapes
measured to prompt and real commands lifted from pool-run transcripts, and dropping any one of the
guard's rules reddens it. `python3 .claude/hooks/unchecked-items-gate-test.py`
and `python3 .claude/hooks/gh-run-wait-guard-test.py` drive their hooks the same way, with measured cases in both
directions; dropping any one rule of either reddens its test. `review-guards-test.py`,
`review-anchor-check-test.py`, which puts a stand-in `gh` on the path, and `round-record-after-compact-test.py`
drive theirs the same way, and `kill-session-scratchpad-procs-test.py` runs its hook on real processes. The guards'
test also fails unless each refusal gives its tool's usage as that tool's header does, read from the `bin/` beside
this folder; and run with no argument, the first two check that the command-reading text the two hooks share is the
same in both.

`git-restore-backup.sh` has no tests, and that is a gap rather than a property of the script. It looks
like a fail-open `cp`, but it decides which commands are destructive, and review measured that decision
missing real forms: `git checkout HEAD <path>` (a path form without `--`), and anything prefixed
`git -C <dir>` or `git -c k=v`, because the prefix pattern expects every leading token to start with a
dash and a value does not. It also always backs up `$CWD`'s repo, so a `-C` target would copy the wrong
one. Under-copying is the whole failure it exists to prevent, so these are worth closing — with cases,
since a regex is exactly the thing that should not be changed on inspection alone.
