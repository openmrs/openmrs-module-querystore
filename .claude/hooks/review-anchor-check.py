#!/usr/bin/env python3
"""PreToolUse(Bash) hook: before a pull-request review is posted with `gh api .../pulls/<n>/reviews --input <file>`,
check each inline comment's anchor against the PR's diff as GitHub has it, and refuse the post when one cannot resolve,
naming each bad anchor and the hunks of its file nearest to it. GitHub refuses the whole review for one such anchor
("Line could not be resolved", HTTP 422), and only after the review's last checks are done: on 2026-12-13 a review
anchored two comments in a test file GitHub showed as a rename, on lines outside its hunks. Added 2026-12-22, from that
day's mining of 74 pr-review sessions. posting.md's Anchoring bullet says which version's line numbers each side takes,
and the bullet after it that a span must fall inside a single diff hunk; this hook checks each anchor against the hunks
GitHub shows.

Before that, and before any other text this reads the command writing to a pull request or an issue on GitHub, it
refuses a write whose text names a PR on the private list (~/.claude/skill-lessons/confidential/PRS, or the file
REVIEW_PRIVATE_LIST names: one line per PR whose ticket is private, its address, then that ticket's key or advisory id),
or that PR's key. pr-review's Step 1 keeps a listed PR's tickets out of what is posted and says nothing of its name;
this does, since on 2026-12-22 three measurement runs drafted a post naming one. The writes: a `gh api` POST, PATCH or
PUT (POST where it gives fields or --input and no method, as gh does) to repos/<owner>/<repo>/pulls or /issues, with or
without a number and a path after it, or to graphql where a field holds "mutation" or the query is in a file, its text
being its field values, each `-F x=@file`'s file and its --input; and `gh pr` or `gh issue` comment, review, edit,
create (or new) or close, or `gh pr merge`, their text being --body, --title, --subject, close's --comment and
--body-file. A payload or body file is read as the anchor check reads a payload, and as it is now where the anchor
check leaves it alone as one the command may write first in a way this cannot read, and a JSON one by its strings, as
GitHub shows them; only a regular file is opened, and one whose name holds a variable or a command this cannot resolve
(a loop's `reply-$n.json`) is read as each file of its folder the name could be; the --input or --body-file, or
without an --input the first @file, is then read in the whole command too, which may write it first under a name of
its own (2026-12-25: two recorded posts wrote their file with a heredoc under the name a loop's variable gave it,
which went unread). A text holding a $ or a backquote (a
variable, a function's argument, a substitution) is also read in the whole command, and so is each regular file a word
after its first $( or backquote names, as the command reader cannot tell what a variable holds and takes a quote inside
$(...) for the text's end (2026-12-24: a key planted in 31 of the 34 bodies on record given by $(cat <<'EOF' ...) went
unread; 2026-12-25: so did one planted in recorded posts whose body a shell function's argument, $(cat FILE; printf ...)
or $(jq -r .body FILE) gave); a command that cannot be split into words is read whole where it holds a gh command that
may post text, with each regular file a word after --input, --body-file, -F or =@ names (a variable in it read as the
literal the command last assigned it), its repository taken as one this cannot tell (2026-12-25: a key planted in the
files of recorded posts that a loop's variable or ${NAME:?} named, or that a command the reader could not split posted,
went unread). A payload the command writes in a way this cannot read (a heredoc that expands, a file a program such as
python3 writes) is read in the whole command too (2026-12-25: a key planted in recorded posts written so went unread),
and as the file is now (2026-12-25: a key planted in the files of 423 recorded posts whose command could write them
first, python3's and mvn's among them, went unread without it); in a command it can split, the whole command is read
less the addresses its own writes go to. Its key counts anywhere,
the PR itself included. Its address, owner/repo#n and repo#n (the repository's name with openmrs- or openmrs-module-
taken off counting too, the owner before it or not, and PR or pull request for the #) count on any other PR or issue;
#n, GH-n, PR n, PRs n, pull request n, prn, pr-n and pull/n only where the write goes to the listed PR's repository, or
to one this cannot tell, a repository spelled through a variable or a command this cannot resolve among them,
`{owner}/{repo}` resolving to the GH_REPO the command gives the write, else the session's. An edit by comment id names
no PR, so one on the listed PR itself is judged as one on another of its repository's, and so is a post on it by a
command that names no repository. Neither check sees a write to anything else (a gist, a release, a pushed commit), nor,
beyond the command's own words, a text written in a way this cannot read (below; what a command substituted into a text
prints, as `$(gh pr view ...)` or `$(python3 -c ...)` does; a file named through a variable or a command this cannot
resolve in a folder's place or as its whole name; what cp or another program copies into a payload before the post, the
file being read as it was), nor a text piped to the write, given with `<<<` or read from `<(...)`, the command's own
words holding it included, nor a file the command writes and posts under names this cannot match: written under a name
it cannot resolve and posted under one it can (`cat > n$n.md` in a loop, then `--body-file n1.md`), written and posted
under two spellings of its path (`/tmp/x.md`, `/private/tmp/x.md`), or posted through a glob (`n*.md`), the command's
own words holding its text included, nor a write substituted inside double quotes after one there that spans lines
(`U="$(gh pr comment ...)"`), nor a GraphQL mutation a field gets from `$(cat FILE)` or from a variable a multi-line
`$(cat <<'EOF' ...)` or `read` set, nor a file a substitution reads through another one's output or after a cd
(`B="$(cat k.md)"; ... --body "$(printf '%s' "$B")"`, `"$(cd sub && cat k.md)"`), nor a gh flag given before the
subcommand (`gh pr -R o/r comment`), nor other spellings (`PR: n`, `../pull/n`, `issues/n`, `#n of repo`, `KEY_n`,
`x-KEY`); a list this cannot read checks nothing.

Per comment in the payload's `comments` (one without a `line`, or with `subject_type` file, is left alone):
- `path` is a file of the PR by its new name, and a renamed file's old name is named as such;
- `line` on `side` (RIGHT unless LEFT is given) falls inside one of the file's hunks: RIGHT in the new-file range of a
  hunk header `@@ -a,b +c,d @@`, LEFT in its old-file range; and so does `start_line` on `start_side` (default `side`),
  in the same hunk. A side is read in any case (`left` is LEFT), and one other than LEFT and RIGHT as RIGHT, BOTH and an
  empty one included (an empty `start_side` takes `side`'s); whether GitHub refuses such a side is not checked, as that
  needs a post: its docs list LEFT and RIGHT for a single comment's side and give a review's comment's side as a string
  with no values (read 2026-12-23).
A line is read by its value, so 45.0 and "45" (a string of the digits 0 to 9, blanks around them aside) are line 45, and
one that is no whole number is refused; whether GitHub takes 45.0 or "45" for 45 is not checked, as that needs a post. A
file GitHub gives no patch for (binary, too large, or renamed with no change, whose diff has no hunk) is not checked, so
no line on it is. Anchors are checked against the PR's files as GitHub gives them now, for its current head: a payload's
commit_id is not read, so a review pinned to an older commit is checked against the head's diff, not that commit's. The
files come from
`gh api repos/<owner>/<repo>/pulls/<n>/files --paginate`, run in the command's directory and given the GH_REPO the
command gives the post, so `{owner}/{repo}` resolve as they would for the post. GitHub lists at most 3,000 of a PR's
files (its REST docs, read 2026-12-22), so when the list holds that many, a comment on a file missing from it is not
refused: the file may be past the cap. The post's address is a path or an address on https://api.github.com, either with
a query string or without, and its flags are read as gh's own parser reads them: one-letter ones run together
(`-iX POST`) or joined to their value (`-XPOST`, `-X=POST`). A post to another host is not checked: one whose address is
on another host, or whose --hostname, or a GH_HOST the command sets for it, names a host other than the one the files
request goes to (the session's GH_HOST, else github.com) or one this hook cannot read.

The payload is checked as the command leaves it for the post: the text of the heredoc `cat >` or `tee` wrote it from, or
that feeds the post's own `--input -`, when that text has nothing to expand; otherwise the file on disk, or for
`--input -` the file stdin is redirected from. It is not checked when the command writes it before the post in a way
this hook cannot read: as the target of a redirect or of an -o or --output value, as a cp destination, named by mv, tee,
sed, rm, git or another program in WRITERS below, or after any program in neither READERS nor WRITERS (an interpreter, a
build tool, a script this hook does not read) unless a heredoc writes it after that program, since such a program may
write it without naming it. A payload piped in is not checked. The command is read as review-guards.py reads it (the
shared text below): wrappers, continued lines, comments, subshells, a word a redirection ends (`--input p.json>out`),
the assignments it makes (export, declare and the like included, and after a keyword), an unquoted $NAME it assigned
split into words, `sh -c` strings, heredocs fed to a shell, the commands substituted with $(...) or backquotes (inside
double quotes, those that end on their line, and none after one that does not), and the scripts a shell runs, whose
commands, a post among them, count as the command's own. A word holding a variable the command does not assign, a loop's
among them, is read as written, so a
post to `pulls/$n/reviews` in `for n in 7 8; do …; done` is none it sees: no post on record had such a number
(2026-12-23). A script run again does again what it did, in its place, so the payload
is the one the command leaves at each post, and a post a script makes again is checked as the payload then is, each text
it runs gone through once (hooks round 5: round 4's reading listed a text read again once and lost the order of its
writes). Anything it cannot read, the files GitHub gives included (within REVIEW_ANCHOR_CHECK_TIMEOUT seconds,
default 30, shared by every post in the command), lets the post through, and so does a failure of either check.
Tests: review-anchor-check-test.py beside this file.
"""
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import time

# the review endpoint as a path, or as an address on api.github.com, a query string allowed
ENDPOINT = re.compile(r"^(?:https://api\.github\.com)?/?(repos/[^/\s]+/[^/\s]+)/pulls/(\d+)/reviews/?(?:\?\S*)?$")
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)
VALUED = {"-X", "--method", "--input", "-H", "--header", "-f", "--raw-field", "-F", "--field", "-q", "--jq", "-t",
          "--template", "--hostname", "-p", "--preview", "--cache"}
EXPANDS = re.compile(r"[$`\\]")  # what an unquoted heredoc's text would have the shell expand
# Programs that write no file they name (a redirect, or an -o or --output value, aside).
READERS = {"cat", "jq", "head", "tail", "wc", "grep", "egrep", "fgrep", "rg", "ls", "stat", "file", "test", "[", "[[",
           "less", "more", "diff", "cmp", "shasum", "sha256sum", "sha1sum", "md5", "md5sum", "json_pp", "echo",
           "printf", "du", "realpath", "readlink", "basename", "dirname", "gh", "tr", "bc", "paste", "cut", "comm",
           "column", "nl", "od", "date", "sleep", "true", "false", ":", "set", "exit", "return", "read", "unset",
           "shift", "wait", "pwd", "local", "declare", "trap", "kill", "pgrep", "ps", "which", "type"}
# Programs that write only files they name.
WRITERS = {"cp", "mv", "ln", "install", "tee", "sed", "rm", "touch", "chmod", "mkdir", "git", "sort", "curl", "wget"}
WRITE = (">", ">|", ">>", "<>")
OUTPUT = ("-o", "-O", "--output")
RANGES = 6  # ranges a refusal shows per comment
# GitHub lists at most this many of a PR's files ("Responses include a maximum of 3000 files": its REST docs, List
# pull requests files, read 2026-12-22)
LISTED = 3000
# The private list: one line per PR whose ticket is private, its address then its ticket's key (or advisory id)
PRIVATE = os.path.expanduser("~/.claude/skill-lessons/confidential/PRS")
# A write to a PR's or an issue's text: a review, a comment, a reply, a comment's or a review's edit, the PR itself
# (a repository a variable or a command gives may be one part of the path, and so may a number)
WRITE_ENDPOINT = re.compile(
    r"^(?:https://api\.github\.com)?/?(repos(?:/(?:\$\([^()]*\)|[^/\s])+){1,2})/(?:pulls|issues)(?:/(\d+))?"
    r"(?:[/?].*)?$", re.S)
GRAPHQL = re.compile(r"^(?:https://api\.github\.com)?/?graphql/?(?:\?\S*)?$")
# The gh commands that post text, and the flags they take a value for
TEXT_COMMANDS = {("pr", "comment"), ("pr", "review"), ("pr", "edit"), ("pr", "create"), ("pr", "new"), ("pr", "close"),
                 ("pr", "merge"), ("issue", "comment"), ("issue", "edit"), ("issue", "create"), ("issue", "new"),
                 ("issue", "close")}
TEXT_VALUED = {"-b", "--body", "-F", "--body-file", "-t", "--title", "-R", "--repo", "-B", "--base", "-H", "--head",
               "-a", "--assignee", "-l", "--label", "-m", "--milestone", "-p", "--project", "-r", "--reviewer", "-T",
               "--template", "--add-assignee", "--remove-assignee", "--add-label", "--remove-label", "--add-project",
               "--remove-project", "--add-reviewer", "--remove-reviewer", "--recover", "--type", "--subject", "-A",
               "--author-email", "--match-head-commit", "--reason", "--duplicate-of"}
TEXT_SAID = {"-b", "--body", "-t", "--title", "--subject"}  # the flags whose value is posted, close's -c aside
FLAG_ONLY = {"review": {"-a", "-r"}, "merge": {"-m", "-r"}}  # --approve, --request-changes; --merge, --rebase
# A command that may post text, read in its raw form where it cannot be split into words
POSTS = re.compile(r"\bgh\s+(?:(?:" + "|".join(rf"{a}\s+{b}" for a, b in sorted(TEXT_COMMANDS)) +
                   r")\b|api\b.*\s(?:-[fF]|--(?:raw-)?field|--input))", re.S)
UNKNOWN = re.compile("[$`\x03\x04]")  # a repository or a text given through a variable or a command this cannot read
# a variable or a command in a file's name, each read as any text there (a loop's `reply-$n.json`)
PIECE = re.compile(r"\$\{[^}]*\}|\$\((?:[^()]|\([^()]*\))*\)|\$(?:[A-Za-z_]\w*|[0-9@*#?$!-])|`[^`]*`"
                   r"|[\x03\x04][0-9a-f]*[\x03\x04]")
# the file a command this cannot split into words posts: --input, --body-file, -F FILE or -F NAME=@FILE
FILE_FLAG = re.compile(r"(?:=@|(?<![\w-])(?:--input|--body-file)(?:=|\s+)|(?<![\w-])-F\s*(?![\"']?[\w\[\].-]+=))"
                       r"((?:\"[^\"\n]*\"|'[^'\n]*'|[^\s\"';|&()<>])+)")
RAW_ASSIGN = re.compile(r"(?<![^\s;&|(])([A-Za-z_]\w*)=(\"[^\"$`\\]*\"|'[^']*'|[^\s;&|()<>\"'$`\\]+)")  # NAME=literal

# ---- Reading a Bash command: the same text is in review-anchor-check.py and review-guards.py; change both. ----
PUNCT = ";&|()\n"
ASSIGN = re.compile(r"^([A-Za-z_]\w*)(\+?)=(.*)$", re.S)  # NAME=VALUE, or NAME+=VALUE, which appends
VAR = re.compile(r"\$(?:\{([A-Za-z_]\w*)(?::?\?[^}]*)?\}|([A-Za-z_]\w*))")
ARRAY = re.compile(r"\$\{([A-Za-z_]\w*)\[[@*]\]\}")  # a whole array, "${NAME[@]}"
HEREDOC = re.compile(r"<<(-?)[ \t]*((?=['\"\\A-Za-z_])(?:'[^'\n]*'|\"[^\"\n]*\"|\\[^\n]|[^\s;&|()<>'\"\\])+)")
DUP = "\x01"  # stands for the & of 2>&1 or &>file, which would otherwise end the command
REDIRECT = re.compile(r"^(\d*|\x01)(>>|>\||>|<>|<<<|<)(\x01?)(.*)$", re.S)
DOC = re.compile(r"^__HEREDOC_(\d+)__$")
SPLIT = "\x02"  # marks an unquoted word that is exactly $NAME or ${NAME}, which the shell splits into words
WHOLE = re.compile(r"\$(?:\{[A-Za-z_]\w*\}|[A-Za-z_]\w*)(?=[ \t\n;&|()<>]|\\\n|$)")
SUBST = "\x03"  # brackets a command substituted into a word, its text in hex: the shell runs it before the command
QUOTED = "\x04"  # brackets one substituted inside double quotes, whose output stays one word
SUBSTS = re.compile("[\x03\x04]([0-9a-f]*)[\x03\x04]")
DECLARES = ("export", "declare", "typeset", "readonly", "local")  # builtins that assign, or export, in the shell
FUNCTION = re.compile(r"(?:^|[\s;&|(){}])(?:function\s+[\w\-]+|[A-Za-z_][\w\-]*\s*\(\s*\))\s*[{(]")
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "fi", "done", "esac"}
HEADS = {"for", "case", "select"}  # a loop's or a case's first line runs nothing
SHELLS = ("sh", "bash", "zsh", "dash", "ksh")  # each reads -c, a file, - and -- as bash does (hooks round 6)
# Programs that run the command after them, with those of their options that take a separate value.
TIMEOUT = {"-s", "--signal", "-k", "--kill-after"}
WRAPPERS = {"env": {"-u", "--unset", "-C", "--chdir", "-P", "-S", "--split-string", "-L", "-U"}, "nohup": set(),
            "command": set(), "setsid": set(), "caffeinate": {"-t", "-w"}, "exec": {"-a"},
            "time": {"-o", "--output", "-f", "--format"}, "timeout": TIMEOUT, "gtimeout": TIMEOUT,
            "nice": {"-n", "--adjustment"}, "arch": {"-arch", "-e", "-d"},
            "stdbuf": {"-i", "-o", "-e", "--input", "--output", "--error"},
            "sudo": {"-u", "--user", "-g", "--group", "-C", "--close-from", "-D", "--chdir", "-h", "--host", "-p",
                     "--prompt", "-r", "--role", "-t", "--type", "-U", "--other-user", "-T", "--command-timeout"}}


def unquote(word):
    """The delimiter a heredoc's word stands for: the word with its quotes and backslashes taken out."""
    return re.sub(r"'([^']*)'|\"([^\"]*)\"|\\(.)", lambda m: next(g for g in m.groups() if g is not None), word)


def scan(command):
    """(the command as the shell reads it: continued lines joined, comments dropped, each >| written >, each heredoc's
    operator replaced by the word __HEREDOC_<k>__ and its body cut out, SPLIT put before each unquoted word that is
    exactly $NAME or ${NAME}, a redirection's target excepted, and each $(...) or `...` outside single quotes that
    closes() ends on its line replaced by its text in hex between two SUBSTs, or two QUOTEDs inside double quotes (none
    there after one there it cannot end), a $((...)) by none, and a SUBST or QUOTED an outer shell left in the command
    (`sh -c "$(...)"`) made one as the double quotes around it here say, and left as it is inside single quotes;
    each heredoc as (quoted, body), in order)."""
    out, docs, pending = [], [], []
    i, n, quote, start, lost = 0, len(command), None, True, False
    while i < n:
        ch = command[i]
        if quote == "'":
            out.append(ch)
            quote = None if ch == "'" else quote
            i += 1
            continue
        if ch == "\\":
            if not command.startswith("\\\n", i):
                out.append(command[i:i + 2])
                start = False
            i += 2
            continue
        if ch in (SUBST, QUOTED):  # an outer shell's substitution (`sh -c "..."`): split as this shell's quotes say
            out.append(QUOTED if quote else SUBST)
            start, i = False, i + 1
            continue
        opens = ch == "`" or command.startswith("$(", i)
        j = closes(command, i) if opens and not (quote and lost) else -1
        # past a double-quoted one it cannot end may come a heredoc's text, where a backquote is text: read none there
        lost = lost or (opens and quote == '"' and j < 0)
        if j > 0:  # a substitution that ends on its line: its text, to run before the command, and no word break
            body = "" if command.startswith("$((", i) else command[i + 2:j - 1] if ch == "$" else command[i + 1:j - 1]
            # in a backquote \\, \` and \$ stand for the character, and \" too inside double quotes (bash 5.3.20)
            body = re.sub(r'\\([\\`$"])' if quote else r"\\([\\`$])", r"\1", body) if ch == "`" else body
            mark = QUOTED if quote else SUBST
            out.append(mark + body.encode().hex() + mark)
            start, i = False, j
            continue
        if quote == '"':
            out.append(ch)
            quote = None if ch == '"' else quote
            i += 1
            continue
        if ch in "'\"":
            out.append(ch)
            quote, start, i = ch, False, i + 1
            continue
        if ch == "#" and start:
            j = command.find("\n", i)
            i = n if j < 0 else j
            continue
        if ch == "`":
            out.append(" ; ")
            start, i = True, i + 1
            continue
        if ch == "&" and ((out and out[-1][-1] in "<>") or command.startswith("&>", i)):
            if not start and command.startswith("&>", i):  # &> ends the word before it, digits too (bash 5)
                out.append(" ")
            out.append(DUP)
            start, i = False, i + 1
            continue
        if command.startswith("<<<", i):
            out.append("<<<" if start or descriptor(out) else " <<<")
            start, i = False, i + 3
            continue
        m = HEREDOC.match(command, i) if command.startswith("<<", i) else None
        if m:
            pending.append((unquote(m.group(2)), m.group(1) == "-", bool(re.search(r"['\"\\]", m.group(2)))))
            out.append(f" __HEREDOC_{len(docs) + len(pending) - 1}__ ")
            start, i = False, m.end()
            continue
        m = WHOLE.match(command, i) if ch == "$" and start and not (out and out[-1][-1] in "<>") else None
        if m:
            out.append(SPLIT + m.group(0))
            start, i = False, m.end()
            continue
        if ch in "<>" and not start and not descriptor(out):  # a redirection ends the word before it, as in bash
            out.append(" ")
        out.append(ch)
        i += 2 if command.startswith(">|", i) else 1  # >| writes as > does (it overrides noclobber): its | is no pipe
        start = ch in " \t\n;&|()<>"
        if ch == "\n":
            for delim, strip, quoted in pending:
                body = []
                while i < n:
                    j = command.find("\n", i)
                    line, i = (command[i:], n) if j < 0 else (command[i:j], j + 1)
                    if (line.lstrip("\t") if strip else line) == delim:
                        break
                    body.append(line)
                docs.append((quoted, "".join(b + "\n" for b in body)))
            pending = []
    docs.extend((quoted, "") for _, _, quoted in pending)
    return "".join(out), docs


def descriptor(out):
    """Whether the word scanned last, back to an unquoted blank or operator character, is a file descriptor's number,
    or the & of &>: a < or > right after it is part of its redirection (`2>log`), not the end of a word."""
    word = ""
    for piece in reversed(out):
        if len(piece) == 1 and piece in " \t\n;&|()<>":
            break
        word = piece + word
    return word == DUP or re.fullmatch("[0-9]+", word) is not None


def closes(command, i, level=0):
    """Just past the end of the $(...), $((...)) or `...` that opens at command[i], when it ends on that line and holds
    no heredoc nor substitutions nested more than 20 deep; else -1. Quotes, backslashes and the substitutions inside it
    are stepped over."""
    n = len(command)
    if level > 20:
        return -1
    if command[i] == "`":
        j = i + 1
        while j < n and command[j] not in "`\n":
            j += 2 if command[j] == "\\" else 1
        return j + 1 if j < n and command[j] == "`" and "<<" not in command[i:j].replace("<<<", "") else -1
    depth, j, quote = 0, i + 1, None
    while j < n and command[j] != "\n":
        ch = command[j]
        if quote == "'":
            quote = None if ch == "'" else quote
        elif ch == "\\":
            j += 1
        elif ch == "`" or command.startswith("$(", j):
            k = closes(command, j, level + 1)
            if k < 0:
                return -1
            j = k
            continue
        elif quote == '"':
            quote = None if ch == '"' else quote
        elif ch in "'\"":
            quote = ch
        elif command.startswith("<<<", j):
            j += 2
        elif command.startswith("<<", j):
            return -1
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return -1


def tokens(text):
    """(is a separator, token) for each token of the scanned text; None when it cannot be split."""
    lex = shlex.shlex(text, posix=True, punctuation_chars=PUNCT)
    lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
    try:
        return [(t != "" and set(t) <= set(PUNCT), t) for t in lex]
    except ValueError:
        return None


def expand(word, st):
    """The word with $NAME, ${NAME}, ${NAME:?...} and ${NAME?...} replaced where the command assigned NAME, $HOME, $PWD
    and $OLDPWD too, in the text of each command substituted into it as well, which the shell runs with them then (the
    file `"$(cat $S/body.md)"` reads), and a leading ~ expanded."""
    def value(m):
        name = m.group(1) or m.group(2)
        known = {"HOME": os.path.expanduser("~"), "PWD": st["here"], "OLDPWD": st["prev"]}
        return st["assigned"].get(name, known.get(name, m.group(0)))

    def inner(m):
        try:
            body = bytes.fromhex(m.group(1)).decode()
        except ValueError:
            return m.group(0)
        return m.group(0)[0] + VAR.sub(value, body).encode().hex() + m.group(0)[-1]
    word = VAR.sub(value, SUBSTS.sub(inner, word))
    return os.path.expanduser(word) if word.startswith("~") else word


READ = {}  # what shell() read: each text a shell runs, by its directory, environment and depth


def walk(command, cwd, env, depth=0, state=None):
    """Each simple command the command runs, in order, as a dict: here (its directory), prog, args, redirects
    ((operator, target, whether it duplicates a descriptor)), env (what it gets), docs (the heredocs fed to it) and read
    (whether it is a shell whose commands follow it among the runs). It follows cd, pushd and popd, undoing them where a
    subshell ends, keeps the arrays it assigns (`NAME=(...)`, and `NAME+=(...)` onto them) for `"${NAME[@]}"`, splits an
    unquoted $NAME or ${NAME} it assigned into words, and reads `sh -c` strings, heredocs fed to a shell, the scripts a
    shell runs (script()) and the commands substituted into a command's words as commands: a substitution is a subshell
    walked from `state`, the command's own, so it has the command's variables, exported or not, and arrays, and gives
    none back. None when it cannot be split, or lies more than three shells, scripts or substitutions deep. The runs
    of a text a shell runs again in the same directory, with the same variables, at the same depth are among them
    once, and where it runs again one run stands for them, with prog "" and their list as `again`, so the order of
    what they do is kept (hooks round 5)."""
    if depth > 3:
        return None
    text, docs = scan(command)
    toks = tokens(text)
    if toks is None:
        return None
    runs, saved, words, array = [], [], [], None
    st = {"here": cwd, "prev": cwd, "assigned": {}, "exported": set(), "dirs": [], "arrays": {}, "scripts": {},
          "function": FUNCTION.search(text) is not None,  # whether `local` can assign: only in a function
          "added": {}}  # by id, each list of runs shell() gave that `runs` holds: a text read again adds it once
    if state is not None:  # a substitution: a copy of the shell's state, the scripts it wrote shared, as files are
        st.update(prev=state["prev"], assigned=dict(state["assigned"]), exported=set(state["exported"]),
                  dirs=list(state["dirs"]), arrays=dict(state["arrays"]), scripts=state["scripts"],
                  function=st["function"] or state["function"], added=state["added"])  # its runs join the shell's
    for separator, tok in toks + [(True, "\n")]:
        m = ASSIGN.match(words[-1]) if array is None and words and separator and tok.startswith("(") else None
        if m and not m.group(3):  # NAME=( ... ): its words, over lines too, are the array's and run nothing
            array, tok = (m.group(1), list(st["arrays"].get(m.group(1), [])) if m.group(2) else []), tok[1:]
            words.pop()
        if array is not None:
            if not separator:
                array[1].extend(expand(w, st) for w in split([tok], st))
                continue
            if ")" not in tok:
                continue
            st["arrays"][array[0]], array, tok = array[1], None, tok[tok.index(")") + 1:]
        if not separator:
            words.append(tok)
            continue
        if words:
            simple(words, st, env, docs, runs, depth)
            words = []
        for ch in tok:
            if ch == "(":
                saved.append(dict(st, assigned=dict(st["assigned"]), exported=set(st["exported"]),
                                  dirs=list(st["dirs"]), arrays=dict(st["arrays"])))
            elif ch == ")" and saved:
                st = saved.pop()
    return runs


def simple(words, st, env, docs, runs, depth):
    """Read one simple command into `runs`, after the commands substituted into its words, or into `st` when it only
    assigns or changes directory."""
    for w in words:
        for body in SUBSTS.findall(w):
            runs.extend(walk(bytes.fromhex(body).decode("utf-8", "replace"), st["here"], env, depth + 1, st) or [])
    prefix, i = {}, 0
    while i < len(words) and ASSIGN.match(words[i]):
        name, value = assignment(words[i], st)
        prefix[name] = value
        i += 1
    words = words[:i] + split(words[i:], st)
    if i == len(words):
        st["assigned"].update(prefix)
        return
    rest, chdir, wrapped = list(words[i:]), None, False
    while rest:
        m = ASSIGN.match(rest[0])
        if rest[0] == "function":  # a function's head, `function NAME`: its body follows
            rest = rest[2:]
            continue
        if rest[0] in HEADS:
            return
        if rest[0] in KEYWORDS or m:
            if m:
                name, value = assignment(rest[0], st)
                prefix[name] = value
            rest.pop(0)
            continue
        name = os.path.basename(expand(rest[0], st))
        if name not in WRAPPERS:
            break
        rest.pop(0)
        wrapped = True
        if name == "env" and rest[:1] == ["-"]:
            rest.pop(0)
        while rest and rest[0].startswith("-") and len(rest[0]) > 1:
            o = rest.pop(0)
            key, eq, value = o.partition("=")
            if name == "command" and o in ("-v", "-V"):
                return  # it prints how a name would run and runs nothing
            if o in WRAPPERS[name] and rest:
                key, value = o, rest.pop(0)
            elif not (eq and key.startswith("--") and key in WRAPPERS[name]):
                continue
            if name == "env" and key in ("-S", "--split-string"):
                try:
                    rest = shlex.split(expand(value, st)) + rest
                except ValueError:
                    return
            elif (name, key) in (("env", "-C"), ("env", "--chdir"), ("sudo", "-D"), ("sudo", "--chdir")):
                chdir = expand(value, st)
        if name in ("timeout", "gtimeout") and rest:
            rest.pop(0)
    if not rest and not wrapped:  # only assignments after a keyword, as in `then M=x`: they assign, as at the start
        st["assigned"].update(prefix)
        return
    if rest and rest[0] in DECLARES and (rest[0] != "local" or st["function"]):  # bash refuses local outside one
        flags = "".join(w[1:] for w in rest[1:] if w.startswith("-"))
        unexport = rest[0] == "export" and "n" in flags  # export -n takes the export away
        for w in (w for w in rest[1:] if not w.startswith(("-", "+"))):
            a = assignment(w, st)
            if a:
                st["assigned"][a[0]] = a[1]
            if unexport:
                st["exported"].discard(a[0] if a else w)
            elif rest[0] == "export" or "x" in flags:
                st["exported"].add(a[0] if a else w)
        return
    words = []
    for w in rest:
        a = ARRAY.fullmatch(w)
        words.extend(st["arrays"][a.group(1)] if a and a.group(1) in st["arrays"] else [expand(w, st)])
    plain, redirects, fed = [], [], []
    k = 0
    while k < len(words):
        w, d, r = words[k], DOC.match(words[k]), REDIRECT.match(words[k])
        k += 1
        if d:
            fed.append(docs[int(d.group(1))])
        elif r:
            target = r.group(4)
            if not target and not r.group(3) and k < len(words) and not DOC.match(words[k]):
                target, k = words[k], k + 1
            redirects.append((r.group(2), target, bool(r.group(3))))
        else:
            plain.append(w)
    if not plain:
        if redirects:  # a group's redirection, or one with no command, still writes its target
            runs.append({"here": st["here"], "prog": "", "args": [], "redirects": redirects, "env": dict(env),
                         "docs": fed, "read": False})
        return
    prog, args = plain[0], plain[1:]
    if prog in ("cd", "pushd", "popd"):
        if prog == "popd":
            if st["dirs"]:
                st["prev"], st["here"] = st["here"], st["dirs"].pop()
            return
        to = [a for a in args if a == "-" or not a.startswith("-")]
        new = st["prev"] if to[:1] == ["-"] else (os.path.join(st["here"], to[0]) if to else os.path.expanduser("~"))
        if prog == "pushd":
            st["dirs"].append(st["here"])
        st["prev"], st["here"] = st["here"], os.path.normpath(new)
        return
    here = os.path.normpath(os.path.join(st["here"], chdir)) if chdir else st["here"]
    got = environment(st, env)
    got.update(prefix)
    run = {"here": here, "prog": prog, "args": args, "redirects": redirects, "env": got, "docs": fed, "read": False}
    runs.append(run)
    name = os.path.basename(prog)
    for op, target, dup in redirects:  # a file written now holds the heredoc cat writes whole, or what is not read
        if not dup and op in (">", ">|", ">>", "<>"):
            whole = op in (">", ">|") and name == "cat" and args in ([], ["-"]) and fed
            st["scripts"][os.path.normpath(os.path.join(here, target))] = fed[-1][1] if whole else None
    if name == "tee":
        for a in args:
            if not a.startswith("-"):
                st["scripts"][os.path.normpath(os.path.join(here, a))] = (
                    fed[-1][1] if fed and not {"-a", "--append"} & set(args) else None)
    inner = []
    if name in SHELLS:
        flags, operand = shell_operand(args)
        inner = [operand] if "c" in flags and operand is not None else []
        if (operand is None and "n" not in flags) or ("s" in flags and not set(flags) & set("cn")):
            inner = [body for _, body in fed]  # its standard input: with -s, its operands are its arguments
        elif operand is not None and not set(flags) & set("cn"):
            inner = [script(os.path.join(here, operand), st, False)]
    elif "/" in prog:
        inner = [script(os.path.join(here, prog), st, True)]
    read = [shell(text, here, got, depth + 1) if text is not None else None for text in inner]
    run["read"] = bool(read) and None not in read  # its commands are among the runs
    for r in read:
        if r and id(r) not in st["added"]:  # a text read again gives the very list it gave, which `runs` holds
            st["added"][id(r)] = r
            runs.extend(r)
        elif r:  # so one run stands for its runs where it runs again
            runs.append(dict(run, prog="", args=[], redirects=[], docs=[], read=False, again=r))


def shell(text, here, env, depth):
    """walk() of a text a shell runs, read once for each directory, environment and depth it runs at: a script run
    again, by itself too, is not read again (hooks round 4: one that ran itself 30 times took 31.8 s to read)."""
    key = (text, here, frozenset(env.items()), depth)
    if key not in READ:
        READ[key] = walk(text, here, env, depth)
    return READ[key]


def assignment(word, st):
    """(NAME, value) for a word that assigns NAME=VALUE, or NAME+=VALUE onto what the command gave NAME; else None. A
    substitution in the value is bracketed as one outside double quotes: an assignment splits neither kind, so
    `X="$(c)"` gives what `X=$(c)` does, and the expansion that later reads the value decides how it splits."""
    m = ASSIGN.match(word)
    if m is None:
        return None
    value = expand(m.group(3), st).replace(QUOTED, SUBST)
    return m.group(1), (st["assigned"].get(m.group(1), "") + value if m.group(2) else value)


def environment(st, env):
    """What a program the command runs next gets: its environment, and what the command assigned and exported."""
    got = dict(env)
    got.update({k: v for k, v in st["assigned"].items() if k in st["exported"] or k in env})
    return got


def script(path, st, by_path):
    """The text of the script a shell runs from `path`: what a heredoc fed to cat or tee wrote there earlier in the
    command, else the file as it is now. A script run by its path is read only when it is an executable file whose #!
    names a shell, or that has no #!, which the shell then runs itself. None when it cannot be read, is over 1 MiB, or
    the command wrote it in a way this does not read."""
    path = os.path.normpath(path)
    if path in st["scripts"]:
        text = st["scripts"][path]
    else:
        try:
            if not os.path.isfile(path) or by_path and not os.access(path, os.X_OK):
                return None
            with open(path, "rb") as f:
                data = f.read((1 << 20) + 1)
        except OSError:
            return None
        if len(data) > 1 << 20 or b"\0" in data[:1024]:
            return None
        text = data.decode("utf-8", "replace")
    head = (text or "").split("\n", 1)[0]
    if by_path and head.startswith("#!"):
        words = [os.path.basename(w) for w in head[2:].split()]
        words = [w for w in words[1:] if not w.startswith("-")] if words[:1] == ["env"] else words
        if not words or words[0] not in SHELLS:
            return None
    return text


def split(words, st):
    """The words, each unquoted $NAME or ${NAME} the command assigned replaced by its value's words, split at blanks as
    the shell splits it (an empty value gives none), and the mark taken off the others."""
    out = []
    for w in words:
        m = VAR.fullmatch(w, 1) if w.startswith(SPLIT) else None
        if m is None:
            out.append(w)
        elif (m.group(1) or m.group(2)) in st["assigned"]:
            out.extend(x for x in re.split(r"[ \t\n]+", st["assigned"][m.group(1) or m.group(2)]) if x)
        else:
            out.append(w[1:])
    return out


def shell_operand(args):
    """(a shell's single-letter options run together, its first operand or None). Each o or O in a group of them takes
    the next argument as its value, in order, as bash's do (`-euo pipefail`), and a lone - ends them as -- does: bash
    5.3 and 3.2, sh and zsh 5.9 read `bash -` from standard input and ran FILE in `bash - FILE` (2026-12-23). bash's
    --rcfile and --init-file take the next argument as their value too: bash 5.3 and 3.2 and sh ran -c and FILE after
    `--rcfile F` and after `--init-file F`, and zsh, dash and ksh refused both and ran nothing (hooks round 6)."""
    k, flags = 0, ""
    while k < len(args) and args[k][:1] in "-+" and args[k] not in ("-", "--"):
        group = "" if args[k].startswith("--") else args[k][1:]
        flags += group
        k += 1 + group.count("o") + group.count("O") + (args[k] in ("--rcfile", "--init-file"))
    if k < len(args) and args[k] in ("-", "--"):
        k += 1
    return flags, (args[k] if k < len(args) else None)
# ---- end of the shared text ----


def written_by(r, path):
    """How run r leaves `path`: None when it does not write it, else the text a heredoc gives it or "" when the hook
    cannot read what it writes."""
    def at(word):
        return os.path.normpath(os.path.join(r["here"], word))
    name, args = os.path.basename(r["prog"]), r["args"]
    quoted, body = r["docs"][-1] if r["docs"] else (False, None)
    known = body if body is not None and (quoted or not EXPANDS.search(body)) else ""
    for op, target, dup in r["redirects"]:
        if not dup and op in WRITE and at(target) == path:
            return known if name == "cat" and op in (">", ">|") and args in ([], ["-"]) else ""
    for k, a in enumerate(args):
        value = a[len("--output="):] if a.startswith("--output=") else None
        if a in OUTPUT and k + 1 < len(args):
            value = args[k + 1]
        if value is not None and at(value) == path:
            return ""
    if name == "tee" and path in [at(a) for a in args if not a.startswith("-")]:
        return "" if any(a in ("-a", "--append") for a in args) else known
    if name == "cp":  # it writes only its destination
        to, sources, k = None, [], 0
        while k < len(args):
            if args[k] in ("-t", "--target-directory") and k + 1 < len(args):
                to, k = args[k + 1], k + 2
                continue
            if args[k].startswith("--target-directory="):
                to = args[k].split("=", 1)[1]
            elif not args[k].startswith("-"):
                sources.append(args[k])
            k += 1
        if to is None and len(sources) > 1:
            to = sources.pop()
        if to is None:
            return None
        into = os.path.isdir(at(to)) or to.endswith("/") or len(sources) > 1
        hit = path in [at(os.path.join(to, os.path.basename(s))) for s in sources] if into else at(to) == path
        return "" if hit else None
    if name in WRITERS and any(os.path.basename(path) in a for a in args + [b for _, b in r["docs"]]):
        return ""
    return None


def opaque(r):
    """Whether run r is a program that may write a file without naming it."""
    name = os.path.basename(r["prog"])
    return bool(name) and not r["read"] and name not in READERS and name not in WRITERS


def in_order(runs, paths, memo, of=None):
    """(the posts `runs` makes, in the order they run, each once, as post_of() gives them with each file's state filled
    in; the state `runs` leaves the payloads at `paths` in, as (that of each it does not write after its last opaque
    run, those it does by path)). A state is (the text a heredoc wrote the payload from, or None for the file; whether
    it is written in a way this hook cannot read), or None where `runs` leaves the state it found. A run standing for a
    text read again (`again`) does what that text's runs do, in its place, each list gone through once (memo), so the
    order of writes is kept for what reading each text once costs (hooks round 5)."""
    of = of or post_of  # what counts as a post: a review's create here, any text written to GitHub for the private list
    if id(runs) in memo:
        return memo[id(runs)]
    found, every, states = {}, None, {}
    for r in runs:
        post = None if "again" in r else of(r)
        inner, (in_every, in_states) = in_order(r["again"], paths, memo, of) if "again" in r else ([post] if post else
                                                                                                [], (None, {}))
        for p in inner:  # a file's state as this point leaves it, unless the runs before it within `again` wrote it
            found.setdefault(p if p[4] is not None else p[:4] + (states.get(p[3], every),) + p[5:])
        if "again" in r:
            every, states = (in_every, dict(in_states)) if in_every else (every, {**states, **in_states})
        elif opaque(r):
            every, states = (None, True), {}
        else:
            for path in paths:
                got = written_by(r, path)
                if got is not None:
                    states[path] = (got, False) if got else (None, True)
    memo[id(runs)] = list(found), (every, states)
    return memo[id(runs)]


def gh_args(args):
    """gh's arguments with each group of one-letter flags taken apart as its flag parser, pflag, takes one: `-iX POST`
    is -i and -X POST, and `-XPOST` and `-X=POST` are -X POST. A letter that takes a value takes the rest of its group,
    else the next word, which is then its value as written."""
    out, k = [], 0
    while k < len(args):
        a = args[k]
        k += 1
        if a.startswith("--") or len(a) < 2 or a[0] != "-":
            out.append(a)
            if a in VALUED and k < len(args):
                out.append(args[k])
                k += 1
            continue
        for p in range(1, len(a)):
            flag, rest = "-" + a[p], a[p + 1:]
            out.append(flag)
            if rest[:1] == "=" and len(rest) > 1:  # -X=POST
                out += [rest[1:]] if flag in VALUED else []
                break
            if flag in VALUED:
                if rest:
                    out.append(rest)
                elif k < len(args):
                    out.append(args[k])
                    k += 1
                break
    return out


def posts(command, cwd):
    """(directory, repo part, PR number, payload path or None for a heredoc on stdin, the payload's text when a heredoc
    gives it, whether the command writes it before the post in a way this hook cannot read, the GH_REPO the command
    gives the post or None) for each review post the command makes, in order, each once."""
    runs = walk(command, cwd, {}) or []
    paths = {p[3] for p in map(post_of, runs) if p and p[3]}  # a text read again has its runs among these already
    return [p[:4] + (p[4] or (None, False)) + p[5:] for p in in_order(runs, paths, {})[0]]


def post_of(r):
    """(directory, repo part, PR number, payload path or None for a heredoc on stdin, that heredoc's (text, or None
    when it expands; whether it expands) or None for a file, the GH_REPO the command gives the post or None) when run r
    posts a review; else None."""
    if os.path.basename(r["prog"]) != "gh" or r["args"][:1] != ["api"]:
        return None
    endpoint, method, payload, host, args, j = None, "POST", None, None, gh_args(r["args"]), 1
    while j < len(args):
        a = args[j]
        if a in VALUED and j + 1 < len(args):
            if a in ("-X", "--method"):
                method = args[j + 1].upper()
            elif a == "--input":
                payload = args[j + 1]
            elif a == "--hostname":
                host = args[j + 1]
            j += 2
            continue
        if a.startswith("--method="):
            method = a.split("=", 1)[1].upper()
        elif a.startswith("--hostname="):
            host = a.split("=", 1)[1]
        elif a.startswith("--input="):
            payload = a.split("=", 1)[1]
        elif not a.startswith("-") and endpoint is None:
            endpoint = a
        j += 1
    m = ENDPOINT.match(endpoint or "")
    if not m or method != "POST" or payload is None:
        return None
    host = r["env"].get("GH_HOST") if host is None else host  # the command's own, as gh takes it
    if host is not None and host.lower() != (os.environ.get("GH_HOST") or "github.com").lower():
        return None  # a post to a host the files request does not go to, or one this cannot read
    gh_repo = r["env"].get("GH_REPO")  # gh fills {owner}/{repo} from it: the files request is given it too
    if payload == "-":
        sources = [t for op, t, dup in r["redirects"] if op == "<" and not dup]
        if not sources and r["docs"]:
            quoted, body = r["docs"][-1]
            unread = not quoted and EXPANDS.search(body) is not None
            return r["here"], m.group(1), m.group(2), None, (None if unread else body, unread), gh_repo
        if not sources:
            return None  # piped in
        payload = sources[-1]
    return r["here"], m.group(1), m.group(2), os.path.normpath(os.path.join(r["here"], payload)), None, gh_repo


def hunks(patch):
    """Each hunk as ((old first, old last), (new first, new last)); a side with no lines is None."""
    out = []
    for m in HUNK.finditer(patch or ""):
        a, b, c, d = int(m.group(1)), int(m.group(2) or 1), int(m.group(3)), int(m.group(4) or 1)
        out.append(((a, a + b - 1) if b else None, (c, c + d - 1) if d else None))
    return out


def number(v):
    """A line by its value: a whole JSON number, 45.0 too, or a string of the digits 0 to 9, blanks around them aside;
    else as given (str.isdigit() also takes "\u00b2", which int() refuses: hooks round 5). Whether GitHub takes 45.0
    or "45" for 45 is not checked: that needs a post."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return int(v) if isinstance(v, str) and v.strip().isascii() and v.strip().isdigit() else v


def whole(line):
    """Whether a line, read by number(), is a whole number: a bool, which Python counts as one, is not."""
    return isinstance(line, int) and not isinstance(line, bool)


def nearest(ranges, line, side):
    """The ranges a refusal names for a line: all of them, or the RANGES nearest it when there are more."""
    if len(ranges) <= RANGES:
        return f"{side} ranges: " + (", ".join(f"{a}-{b}" for a, b in ranges) or "none")
    gap = (lambda r: 0 if r[0] <= line <= r[1] else min(abs(line - r[0]), abs(line - r[1]))) if isinstance(
        line, int) else (lambda r: 0)
    shown = sorted(sorted(ranges, key=lambda r: (gap(r), r[0]))[:RANGES])
    return (f"the {RANGES} {side} ranges nearest it, of {len(ranges)}: "
            + ", ".join(f"{a}-{b}" for a, b in shown))


def problems(payload, files):
    """What is wrong with each comment's anchor, given the PR's files as GitHub lists them."""
    by_name = {f["filename"]: f for f in files}
    renamed = {f["previous_filename"]: f["filename"] for f in files if f.get("previous_filename")}
    out = []
    for n, c in enumerate(payload.get("comments") or [], 1):
        if not isinstance(c, dict) or c.get("subject_type") == "file" or c.get("line") is None:
            continue
        path, side = c.get("path"), str(c.get("side") or "RIGHT").upper()
        where = f"comment {n} ({path}:{c['line']} {side})"
        if path not in by_name:
            if path in renamed or len(files) < LISTED:  # past the cap, a file missing from the list may be the PR's
                out.append(f"{where}: {path} is a renamed file's old name; use its new one, {renamed[path]}"
                           if path in renamed else f"{where}: {path} is not a file of this PR")
            continue
        patch = by_name[path].get("patch")
        if not patch:
            continue
        ends = [(number(c["line"]), side)]
        if c.get("start_line") is not None:
            ends.insert(0, (number(c["start_line"]), str(c.get("start_side") or side).upper()))
        hs = hunks(patch)

        def inside(h, line, s):
            r = h[0] if s == "LEFT" else h[1]
            return r is not None and whole(line) and r[0] <= line <= r[1]

        if not any(all(inside(h, line, s) for line, s in ends) for h in hs):
            ranges = [r for h in hs for r in [h[0] if side == "LEFT" else h[1]] if r]
            what = "the span is not inside one hunk" if len(ends) == 2 else "the line is outside the diff's hunks"
            what = what if all(whole(line) for line, _ in ends) else "the line is not a whole number"
            out.append(f"{where}: {what} ({nearest(ranges, ends[-1][0], side)})")
    return out


def pr_files(here, repo, number, timeout, gh_repo=None):
    """The PR's files, one JSON object a line, or None when gh fails, even after printing some of them; gh is given
    gh_repo as GH_REPO when it is not None. The lines are split at "\n" alone: splitlines() also cuts at U+2028 and
    U+0085, which a patch may hold and the JSON carry raw."""
    p = subprocess.run(["gh", "api", f"{repo}/pulls/{number}/files", "--paginate", "--jq",
                        ".[] | {filename, previous_filename, status, patch}"],
                       cwd=here if os.path.isdir(here) else None, capture_output=True, text=True, timeout=timeout,
                       env=None if gh_repo is None else dict(os.environ, GH_REPO=gh_repo))
    if p.returncode != 0:
        return None
    return [json.loads(line) for line in p.stdout.split("\n") if line.strip()]


def refusal(command, cwd):
    deadline = time.monotonic() + float(os.environ.get("REVIEW_ANCHOR_CHECK_TIMEOUT", "30"))
    fetched = {}
    for here, repo, number, path, text, unread, gh_repo in posts(command, cwd):
        if unread:
            continue
        try:
            if text is None:
                with open(path) as f:
                    payload = json.load(f)
            else:
                payload = json.loads(text)
        except (OSError, ValueError, TypeError):
            continue
        if not isinstance(payload, dict) or not payload.get("comments"):
            continue
        if (here, repo, number, gh_repo) not in fetched:
            left = deadline - time.monotonic()
            try:
                fetched[here, repo, number, gh_repo] = pr_files(here, repo, number, left, gh_repo) if left > 0 else None
            except (OSError, ValueError, subprocess.SubprocessError):
                fetched[here, repo, number, gh_repo] = None
        files = fetched[here, repo, number, gh_repo]
        bad = problems(payload, files) if files else []
        if bad:
            shown = "; ".join(bad[:8]) + (f"; and {len(bad) - 8} more" if len(bad) > 8 else "")
            return (f"Refused: GitHub would refuse this whole review (HTTP 422, \"Line could not be resolved\"), "
                    f"since {len(bad)} of its inline comments cannot anchor on PR {number}'s diff as GitHub has it: "
                    f"{shown}. "
                    f"Take each line from that diff (`{'' if gh_repo is None else f'GH_REPO={gh_repo} '}gh api "
                    f"{repo}/pulls/{number}/files --paginate --jq '.[] | "
                    f"{{filename, patch}}'`), not from a local diff: GitHub may show a moved file as a rename with "
                    f"only its changed hunks. posting.md's Anchoring bullet says which version's line numbers each "
                    f"side takes.")
    return None


# ---------------------------------------------------------------- the private list's names
def private_list():
    """[(owner, repo, number, key or None)] for each line of the private list, lowercased; [] when it cannot be read."""
    entries = []
    try:
        with open(os.environ.get("REVIEW_PRIVATE_LIST") or PRIVATE) as f:
            lines = f.read().splitlines()
    except (OSError, ValueError):
        return entries
    for line in lines:
        words = line.split()
        m = re.search(r"github\.com/([^/\s]+)/([^/\s]+)/pull/(\d+)", words[-2] if len(words) >= 2 else "")
        if m:
            entries.append((m.group(1).lower(), m.group(2).lower(), m.group(3), words[-1].lower() or None))
    return entries


def stdin_source(r):
    """For a run reading its text from stdin: (path, None) for a redirected file, (None, (text, unread)) for a heredoc,
    or None when it is piped in."""
    sources = [t for op, t, dup in r["redirects"] if op == "<" and not dup]
    if sources:
        return os.path.normpath(os.path.join(r["here"], sources[-1])), None
    if r["docs"]:
        quoted, body = r["docs"][-1]
        unread = not quoted and EXPANDS.search(body) is not None
        return None, (None if unread else body, unread)
    return None


def unbracketed(text):
    """The text with each command substituted into it put back as that command's own text."""
    def one(m):
        try:
            return bytes.fromhex(m.group(1)).decode()
        except ValueError:
            return m.group(0)
    return SUBSTS.sub(one, text)


def write_of(r):
    """(directory, repo part or None, PR or issue number or None, file path or None, that file's state or None, the
    GH_REPO the command gives the write, the texts the command line gives it, what it is, the other files it reads, the
    word naming where it goes or None) when run r writes text to GitHub with gh; else None. A state is (a heredoc's
    text, or None when it expands; whether it is unread)."""
    if os.path.basename(r["prog"]) != "gh":
        return None
    a = r["args"]
    gh_repo = r["env"]["GH_REPO"] if "GH_REPO" in r["env"] else os.environ.get("GH_REPO")  # the command's, else ours
    texts, path, state, repo, number, files, address = [], None, None, None, None, [], None
    if a[:1] == ["api"]:
        endpoint, method, payload, host, fields, j, args = None, None, None, None, [], 1, gh_args(a)
        while j < len(args):
            x = args[j]
            if x in VALUED and j + 1 < len(args):
                v = args[j + 1]
                if x in ("-X", "--method"):
                    method = v.upper()
                elif x == "--input":
                    payload = v
                elif x == "--hostname":
                    host = v
                elif x in ("-f", "--raw-field", "-F", "--field"):
                    fields.append((x, v))
                j += 2
                continue
            flag, eq, v = x.partition("=")
            if x.startswith("--") and eq:
                if flag == "--method":
                    method = v.upper()
                elif flag == "--hostname":
                    host = v
                elif flag == "--input":
                    payload = v
                elif flag in ("--raw-field", "--field"):
                    fields.append((flag, v))
            elif not x.startswith("-") and endpoint is None:
                endpoint = x
            j += 1
        method = method or ("POST" if fields or payload is not None else "GET")  # gh's own default
        host = r["env"].get("GH_HOST") if host is None else host
        if method not in ("POST", "PATCH", "PUT") or (
                host is not None and host.lower() != (os.environ.get("GH_HOST") or "github.com").lower()):
            return None
        for flag, v in fields:
            value = v.partition("=")[2]
            if flag in ("-F", "--field") and value.startswith("@"):  # gh reads the value from that file, or stdin
                if payload is None:
                    payload = value[1:]
                elif value != "@-":
                    files.append(os.path.normpath(os.path.join(r["here"], value[1:])))
            else:
                texts.append(value)
        address, m = endpoint, WRITE_ENDPOINT.match(endpoint or "")
        if m:
            repo, number = m.group(1), m.group(2)
        elif not (GRAPHQL.match(endpoint or "") and (
                payload is not None or any("mutation" in unbracketed(t) for t in texts))):
            return None  # a GraphQL query whose text is in a file may be a mutation: it counts as one
        what = "gh api write"
    elif len(a) >= 2 and (a[0], a[1]) in TEXT_COMMANDS:
        payload, rest, j = None, a[2:], 0
        said = TEXT_SAID | ({"-c", "--comment"} if a[1] == "close" else set())
        valued = (TEXT_VALUED | said) - FLAG_ONLY.get(a[1], set())
        while j < len(rest):
            x = rest[j]
            flag, eq, v = x.partition("=")
            if x.startswith("--") and eq:
                step = 1
            elif x in valued and j + 1 < len(rest):
                flag, v, step = x, rest[j + 1], 2
            elif len(x) > 2 and x[0] == "-" and x[1] != "-" and "-" + x[1] in valued:
                flag, v, step = "-" + x[1], x[2:], 1
            else:
                if not x.startswith("-") and number is None:
                    m = re.match(r"^(?:https://github\.com/([^/\s]+/[^/\s]+)/(?:pull|issues)/)?#?(\d+)(?:[/?#]\S*)?$",
                                 x)
                    if m:
                        number, repo, address = m.group(2), ("repos/" + m.group(1) if m.group(1) else repo), x
                j += 1
                continue
            if flag in said:
                texts.append(v)
            elif flag in ("-F", "--body-file"):
                payload = v
            elif flag in ("-R", "--repo"):
                repo = "repos/" + "/".join(v.split("/")[-2:])
            j += step
        what = f"gh {a[0]} {a[1]}"
    else:
        return None
    if payload == "-":
        got = stdin_source(r)
        if got is None:
            return None if not (texts or files) else (r["here"], repo, number, None, ("", False), gh_repo,
                                                      tuple(texts), what, tuple(files), address)
        path, state = got
    elif payload is not None:
        path = os.path.normpath(os.path.join(r["here"], payload))
    else:
        state = ("", False)  # no file: the command line's texts are all it writes
    return r["here"], repo, number, path, state, gh_repo, tuple(texts), what, tuple(files), address


def strings(value):
    """Every string a JSON value holds, its keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def spelled(entry, same, own):
    """The ways a text names a listed PR: its address, owner/repo#n, repo#n or its short name's (each with or without
    the owner, and with PR or pull request for the #), and its key; where the text is posted to the PR's own
    repository, or to one this cannot tell, #n, GH-n, PR n, PRs n, pull request n, prn, pr-n and pull/n too; on the PR
    itself, its key alone."""
    owner, repo, n, key = entry
    o, r, short = re.escape(owner), re.escape(repo), re.escape(re.sub(r"^openmrs-(?:module-)?", "", repo))
    found = [rf"(?<![A-Za-z0-9-]){re.escape(key)}(?![A-Za-z0-9])"] if key else []
    if own:
        return re.compile("|".join(found), re.I) if found else None
    found += [rf"(?<![\w.-]){o}/{r}/(?:pulls?|issues)/{n}(?!\d)", rf"(?<![\w./-]){o}/{r}#{n}(?!\d)",
              rf"(?<![\w./-])(?:{o}/)?(?:{r}|{short})(?:\s*#|\s+(?:PR|pull request)\s*#?\s*){n}(?!\d)"]
    if same:
        found += [rf"(?<![A-Za-z0-9#&])#{n}(?![A-Za-z0-9])", rf"(?<![\w-])GH-{n}(?!\w)",
                  rf"\b(?:PRs?|pull requests?)\s*#?\s*{n}(?!\d)", rf"\bpr-?{n}(?!\d)", rf"(?<![\w/])pulls?/{n}(?!\d)"]
    return re.compile("|".join(found), re.I)


def named(texts, entries, repo, number):
    """The first spelling of a listed PR, or of its key, the texts hold, as written; None when they hold none. `repo` is
    the "owner/repo" written to, None when this cannot tell, and `number` the PR or issue, None likewise."""
    pats = [spelled(e, repo is None or repo == f"{e[0]}/{e[1]}",
                    repo == f"{e[0]}/{e[1]}" and number == e[2]) for e in entries]
    for text in texts:
        try:
            parts = list(strings(json.loads(text)))  # a JSON payload: its strings, as GitHub will show them
        except (ValueError, TypeError, RecursionError):
            parts = [re.sub(r"\\[nrt]", " ", text)]  # a line break a GraphQL string or $'...' spells as \n
        for part in parts:
            for p in pats:
                m = p.search(part) if p else None
                if m:
                    return m.group(0)
    return None


def substituted_files(text, here):
    """Each word after a text's first $( or backquote, and each word of a command the command reader leaves bracketed
    in SUBST or QUOTED, as a path under the directory `here`: the files its substitutions may read
    (`cat FILE; printf ...`, `<FILE`, `jq -r .body FILE`), and words that name none."""
    starts = [i for i in (text.find("$("), text.find("`")) if i >= 0]
    found = [text[min(starts):]] if starts else []
    for m in SUBSTS.finditer(text):
        try:
            found.append(bytes.fromhex(m.group(1)).decode())
        except ValueError:
            pass
    return [os.path.normpath(os.path.join(here, os.path.expanduser(w))) for b in found
            for w in re.split(r"[\s'\"()<>;&|`]+", b) if w]


def refused(what, hit, where):
    return (f"Refused: this {what} names {hit!r}{where}, which the private list "
            f"(~/.claude/skill-lessons/confidential/PRS) holds: a PR whose ticket is private, or that ticket. "
            f"pr-review's Step 1 keeps a listed PR's tickets, quotes, links and what its code let an attacker "
            f"do out of what is posted, and a post on another PR that names it points readers at it. Say what "
            f"it showed without naming it. Where naming it is meant (on that PR itself, which this hook cannot tell "
            f"from an edit by comment id, nor from a command that names no repository or cannot be split into "
            f"words), the user can post it themselves.")


def matching(path):
    """The files a path may name: itself, or where its name holds a variable or a command this cannot resolve, each
    file of its directory the name could be, each such part read as any text; none where one is in a directory's place
    or is the whole name."""
    if not UNKNOWN.search(path):
        return [path]
    head, name = os.path.split(path)
    pattern = PIECE.sub("\0", name)
    if UNKNOWN.search(head) or UNKNOWN.search(pattern) or not pattern.strip("\0"):
        return []
    return glob.glob(os.path.join(glob.escape(head), glob.escape(pattern).replace("\0", "*")))


def contents(paths):
    """The text of each regular file among `paths`: a named pipe would hold the hook until its timeout."""
    found = []
    for f in paths:
        if os.path.isfile(f):
            try:
                with open(f, errors="replace") as fh:
                    found.append(fh.read())
            except OSError:
                pass
    return found


def posted_files(command, here):
    """The files a command this cannot split into words may post: each word after --input, --body-file, -F or =@, a
    variable in it read as the literal the command last assigned it before that word, $HOME as the user's home, and a
    relative name under `here`."""
    found = []
    for m in FILE_FLAG.finditer(command):
        said = {"HOME": os.path.expanduser("~")}
        said.update((k, v.strip("\"'")) for k, v in RAW_ASSIGN.findall(command[:m.start()]))
        word = "".join(q or s or w for q, s, w in re.findall(r"\"([^\"]*)\"|'([^']*)'|([^\"']+)", m.group(1)))
        word = VAR.sub(lambda v: said.get(v.group(1) or v.group(2), v.group(0)), word)
        found += matching(os.path.normpath(os.path.join(here, os.path.expanduser(word))))
    return found


def private_refusal(command, cwd):
    entries = private_list()
    if not entries:
        return None
    runs = walk(command, cwd, {})
    if runs is None:  # one that cannot be split into words is read whole where it may post text, and its files
        if not POSTS.search(command):
            return None
        hit, where = named([command], entries, None, None), " (in the whole command, which cannot be split into words)"
        if not hit:
            hit, where = (named(contents(posted_files(command, cwd)), entries, None, None),
                          " (in a file it posts; the command cannot be split into words)")
        return refused("command", hit, where) if hit else None
    paths = {w[3] for w in map(write_of, runs) if w and w[3]}
    rest = command  # the whole command, less the addresses its own writes go to: where they go, not what they say
    for a in {w[9] for w in map(write_of, runs) if w and w[9] and "/" in w[9]}:
        rest = re.sub(r"(?<![^\s'\"=])" + re.escape(a) + r"(?![^\s'\";&|)])", " ", rest)
    for here, part, number, path, state, gh_repo, texts, what, files, _ in in_order(runs, paths, {}, write_of)[0]:
        text, unread = state or (None, False)
        # a file named through a variable this cannot resolve: the command may write it first under a name of its own
        named_unresolved = path is not None and UNKNOWN.search(path) is not None
        whole = (" (in the whole command, which writes its text in a way this cannot read)" if unread else
                 " (in the whole command, which names its file through a variable or a command)"
                 if named_unresolved else "")
        bodies, files = list(texts), list(files)
        if text:
            bodies.append(text)
        elif path and text is None:  # as it is now too, where the command may write it first in a way this cannot read
            files.insert(0, path)
        for t in texts:  # a variable's or a command's: the command reader cannot tell what it holds, and may cut
            if UNKNOWN.search(t):  # $(...) short at a quote inside it
                files += substituted_files(t, here)
                whole = " (in the whole command: a variable or a command gives its text)"
        bodies += contents(m for f in files for m in matching(f))
        repo, gh = None, ("/".join(gh_repo.lower().split("/")[-2:]) if gh_repo and not UNKNOWN.search(gh_repo)
                          else None)
        if part is None:
            repo = gh if what != "gh api write" else None
        elif not UNKNOWN.search(part):  # {owner}/{repo} resolve to GH_REPO, as gh does; [HOST/]OWNER/REPO
            repo = part[len("repos/"):].lower() if "{" not in part else gh
        hit, where = named(bodies, entries, repo, number), ""
        if not hit and whole:
            hit, where = named([rest], entries, repo, number), whole
        if hit:
            return refused(what, hit, where)
    return None


def main():
    try:
        data = json.load(sys.stdin)
        command, cwd = data["tool_input"]["command"], data.get("cwd") or os.getcwd()
    except Exception:  # a hook that fails closed stops every Bash call
        return 0
    reason = None
    for check in (private_refusal, refusal):  # each fails open on its own
        try:
            reason = check(command, cwd)
        except Exception:
            reason = None
        if reason:
            break
    if reason:
        json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                          "permissionDecisionReason": reason}}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
