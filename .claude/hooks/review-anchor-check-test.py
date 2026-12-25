#!/usr/bin/env python3
"""Tests for review-anchor-check.py. Each case feeds the hook what Claude Code sends a PreToolUse hook (JSON on stdin),
with a stand-in `gh` first on PATH that answers the files request from a canned list and logs each call with the
directory it ran in, and reads the hook's answer. With no HOOK given, it also checks that the command-reading text the
two review hooks share is the same in both. Run `python3 review-anchor-check-test.py [HOOK]`; HOOK defaults to the
file beside this one. Exit 0 when every case passes, 1 otherwise."""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "review-anchor-check.py")
FAKE_GH = r'''#!/usr/bin/env python3
import os, sys, time
with open(os.environ["FAKE_GH_LOG"], "a") as f:
    f.write(os.getcwd() + "\t" + " ".join(sys.argv[1:]) + "\t" + os.environ.get("GH_REPO", "-") + "\n")
time.sleep(float(os.environ.get("FAKE_GH_SLEEP", "0")))
slow = os.environ.get("FAKE_GH_SLOW_PR", ":").split(":")  # PR:seconds, one PR whose files arrive late
if slow[0] and f"/pulls/{slow[0]}/" in " ".join(sys.argv):
    time.sleep(float(slow[1]))
if os.environ.get("FAKE_GH_EXIT"):  # after printing FAKE_GH_PAGES of the files, none by default
    lines = open(os.environ["FAKE_GH_FILES"]).read().split("\n")
    sys.stdout.write("".join(line + "\n" for line in lines[:int(os.environ.get("FAKE_GH_PAGES", "0"))]))
    sys.stderr.write("gh: Not Found (HTTP 404)\n")
    sys.exit(int(os.environ["FAKE_GH_EXIT"]))
if sys.argv[1:2] == ["api"] and sys.argv[2].endswith("/files"):
    # {owner}/{repo} resolve to the GH_REPO gh is given, as gh's do: FAKE_GH_OTHER answers for o/other
    other = "{owner}/{repo}" in sys.argv[2] and os.environ.get("GH_REPO") == "o/other"
    sys.stdout.write(open(os.environ["FAKE_GH_OTHER" if other else "FAKE_GH_FILES"]).read())
'''
# GitHub's own shapes: a modified file with two hunks, an added file, a renamed file, a file with no patch,
# and a removed file (hooks round 7)
FILES = [
    {"filename": "src/Mod.java", "previous_filename": None, "status": "modified",
     "patch": "@@ -10,6 +10,8 @@ class Mod {\n a\n-b\n+c\n+d\n+e\n f\n g\n h\n@@ -40,3 +42,4 @@ void m() {\n x\n+y\n z"
              "\n w\n@@ -50 +53 @@ void n() {\n-p\n+q"},
    {"filename": "src/New.java", "previous_filename": None, "status": "added",
     "patch": "@@ -0,0 +1,5 @@\n+1\n+2\n+3\n+4\n+5"},
    {"filename": "test/NewTest.java", "previous_filename": "test/OldTest.java", "status": "renamed",
     "patch": "@@ -4,15 +4,20 @@ import x;\n ctx\n+add"},
    {"filename": "big/Huge.java", "previous_filename": None, "status": "added"},
    {"filename": "src/Removed.java", "previous_filename": None, "status": "removed",
     "patch": "@@ -1,3 +0,0 @@\n-a\n-b\n-c"},
]
# Runs the hook with its clock moved SHIFT seconds on from its second reading, as if that time had gone by after it set
# its deadline; subprocess, imported first, keeps the real clock for gh's timeout.
CLOCK = r'''
import runpy, subprocess, sys, time
real, shift, readings = time.monotonic, float(sys.argv[2]), []
def monotonic():
    readings.append(None)
    return real() + (shift if len(readings) > 1 else 0)
time.monotonic = monotonic
sys.argv = sys.argv[1:2]
runpy.run_path(sys.argv[0], run_name="__main__")
'''


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    return path


def shared(name):
    """The text between the shared-text markers in a hook beside this file, or "" when the markers are missing."""
    text = open(os.path.join(HERE, name)).read()
    start, end = text.find("# ---- Reading a Bash command:"), text.find("# ---- end of the shared text ----")
    return text[start:end] if 0 <= start < end else ""


def main():
    t = tempfile.mkdtemp(prefix="review-anchor-check-test-")
    write(f"{t}/bin/gh", FAKE_GH)
    os.chmod(f"{t}/bin/gh", 0o755)
    files = write(f"{t}/files.jsonl", "".join(json.dumps(f) + "\n" for f in FILES))
    hunks = "".join(f"@@ -{10 * k + 1},2 +{10 * k + 1},2 @@\n a\n b\n" for k in range(300))
    many = write(f"{t}/many.jsonl", json.dumps({"filename": "big/Many.java", "previous_filename": None,
                                                "status": "modified", "patch": hunks}) + "\n")
    sep = write(f"{t}/sep.jsonl", "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in [
        {"filename": "src/Sep.java", "previous_filename": None, "status": "modified",
         "patch": "@@ -1,2 +1,2 @@\n-a\u2028b\n+a\u0085b\n c"}] + FILES))
    clock_py = write(f"{t}/clock.py", CLOCK)
    other = write(f"{t}/other.jsonl", json.dumps({"filename": "src/Other.java", "previous_filename": None,
                                                  "status": "modified", "patch": "@@ -1,3 +1,4 @@\n a\n+b\n c\n d"})
                  + "\n")
    os.makedirs(f"{t}/sub")
    log = f"{t}/gh.log"

    def hook(command, cwd=t, env=None, raw=None, clock=None):
        """The hook's refusal and the gh calls it made; an env value of None unsets that variable, and `clock` runs the
        hook with its clock moved that many seconds on once it has set its deadline (CLOCK)."""
        e = dict(os.environ, PATH=f"{t}/bin:" + os.environ["PATH"], FAKE_GH_FILES=files, FAKE_GH_LOG=log,
                 REVIEW_ANCHOR_CHECK_TIMEOUT="3", FAKE_GH_OTHER=other, GH_REPO=None,
                 REVIEW_PRIVATE_LIST=f"{t}/no-private-list")
        e.update(env or {})
        e = {k: v for k, v in e.items() if v is not None}
        open(log, "w").close()
        data = raw if raw is not None else json.dumps({"session_id": "t", "cwd": cwd, "hook_event_name": "PreToolUse",
                                                       "tool_name": "Bash", "tool_input": {"command": command}})
        run = [sys.executable, HOOK] if clock is None else [sys.executable, clock_py, HOOK, str(clock)]
        p = subprocess.run(run, input=data, capture_output=True, text=True, env=e, timeout=60)
        if p.returncode != 0 or p.stderr:
            raise RuntimeError(f"exit {p.returncode}: {p.stderr.strip()}")
        calls = open(log).read().splitlines()
        if not p.stdout.strip():
            return None, calls
        out = json.loads(p.stdout)["hookSpecificOutput"]
        if out["hookEventName"] != "PreToolUse" or out["permissionDecision"] != "deny":
            raise RuntimeError(f"unexpected answer {out}")
        return out["permissionDecisionReason"], calls

    def payload(name, *comments, body="b"):
        return write(f"{t}/{name}.json", json.dumps({"event": "COMMENT", "body": body, "comments": list(comments)}))

    def c(path, line, side=None, **kw):
        d = {"path": path, "line": line, "body": "x"}
        if side:
            d["side"] = side
        d.update(kw)
        return d

    post = "gh api repos/o/r/pulls/7/reviews --input {}"
    bad30 = json.dumps({"comments": [c("src/Mod.java", 30)]})
    # scripts that write one payload in turn, one that posts it, and one that runs a program this cannot read
    g, turn = f"{t}/turn", f"{t}/turn/p.json"
    for name, line in (("good", 45), ("bad", 18)):
        write(f"{g}/{name}.sh", f"cat > {turn} <<'EOF'\n" + json.dumps({"comments": [c("src/Mod.java", line)]})
              + "\nEOF\n")
    write(f"{g}/post.sh", post.format(turn) + "\n")
    write(f"{g}/opaque.sh", "python3 make.py\n")
    write(f"{g}/other.sh", f"echo x > {g}/other.txt\n")  # it writes a file that is no payload
    cases = [
        # (name, command, refused: None | the words the reason must hold, whether the files were fetched)
        ("RIGHT lines in each hunk and the added file", post.format(payload(
            "ok1", c("src/Mod.java", 10), c("src/Mod.java", 17, "RIGHT"), c("src/Mod.java", 45), c("src/New.java", 5))),
         None, True),
        ("LEFT lines in the old ranges", post.format(payload(
            "ok2", c("src/Mod.java", 11, "LEFT"), c("src/Mod.java", 42, "LEFT"))), None, True),
        ("a span inside one hunk", post.format(payload("ok3", c("src/Mod.java", 16, start_line=10))), None, True),
        ("a LEFT start and a RIGHT end in one hunk", post.format(payload(
            "ok4", c("src/Mod.java", 12, "RIGHT", start_line=11, start_side="LEFT"))), None, True),
        ("a renamed file by its new name, inside its hunk", post.format(payload("ok5", c("test/NewTest.java", 23))),
         None, True),
        ("a file with no patch", post.format(payload("ok6", c("big/Huge.java", 900))), None, True),
        ("a comment by position, and a file comment", post.format(payload(
            "ok7", {"path": "src/Mod.java", "position": 3, "body": "x"},
            {"path": "src/Mod.java", "subject_type": "file", "body": "x"})), None, True),
        ("a line as a digit string, a side in lower case",
         post.format(payload("ok8", c("src/Mod.java", "45", "right"))), None, True),
        ("a one-line hunk whose header gives no counts", post.format(payload("ok9", c("src/Mod.java", 53))), None,
         True),
        ("a LEFT start outside every RIGHT range", post.format(payload(
            "ok10", c("src/Mod.java", 43, "RIGHT", start_line=40, start_side="LEFT"))), None, True),
        ("a lower-case left outside every RIGHT range", post.format(payload("ok11", c("src/Mod.java", 40, "left"))),
         None, True),
        ("a LEFT span whose start gives no side, which takes the comment's", post.format(payload(
            "ok13", c("src/Mod.java", 42, "LEFT", start_line=40))), None, True),
        ("a RIGHT line between the hunks", post.format(payload("bad1", c("src/Mod.java", 18))),
         "comment 1 (src/Mod.java:18 RIGHT): the line is outside the diff's hunks (RIGHT ranges: 10-17, 42-45, 53-53)",
         True),
        ("a LEFT line past the old ranges", post.format(payload("bad2", c("src/Mod.java", 43, "LEFT"))),
         "(LEFT ranges: 10-15, 40-42, 50-50)", True),
        ("a LEFT line on an added file", post.format(payload("bad3", c("src/New.java", 1, "LEFT"))),
         "(LEFT ranges: none)", True),
        ("a LEFT line on a removed file", post.format(payload("removed-left", c("src/Removed.java", 3, "LEFT"))), None,
         True),
        ("a RIGHT line on a removed file", post.format(payload("removed-right", c("src/Removed.java", 1))),
         "comment 1 (src/Removed.java:1 RIGHT): the line is outside the diff's hunks (RIGHT ranges: none)", True),
        ("a span across two hunks", post.format(payload("bad4", c("src/Mod.java", 43, start_line=12))),
         "the span is not inside one hunk", True),
        ("the 2026-12-13 shape: a renamed file's line outside its hunks", post.format(payload(
            "bad5", c("src/Mod.java", 10), c("test/NewTest.java", 31))), "comment 2 (test/NewTest.java:31 RIGHT)",
         True),
        ("comments by position and by file are passed over, not read as lines", post.format(payload(
            "passed-over", {"path": "src/Mod.java", "position": 3, "body": "x"},
            {"path": "src/Mod.java", "subject_type": "file", "body": "x"}, c("src/Mod.java", 18))),
         "comment 3 (src/Mod.java:18 RIGHT)", True),
        ("a renamed file's old name", post.format(payload("bad6", c("test/OldTest.java", 5))),
         "renamed file's old name; use its new one, test/NewTest.java", True),
        ("a file not in the PR", post.format(payload("bad7", c("src/Gone.java", 5))), "not a file of this PR", True),
        ("each bad anchor is named", post.format(payload("bad8", c("src/Mod.java", 1), c("src/Mod.java", 99))),
         "2 of its inline comments cannot anchor on PR 7's diff as GitHub has it: comment 1 (src/Mod.java:1 RIGHT): "
         "the line is outside the diff's hunks (RIGHT ranges: 10-17, 42-45, 53-53); comment 2 (src/Mod.java:99 RIGHT)",
         True),
        ("past eight bad anchors, the rest are counted", post.format(payload(
            "bad9", *[c("src/Mod.java", 100 + k) for k in range(9)])), "comment 8 (src/Mod.java:107 RIGHT): the line "
         "is outside the diff's hunks (RIGHT ranges: 10-17, 42-45, 53-53); and 1 more.", True),
        ("the endpoint with a trailing /", f"gh api repos/o/r/pulls/7/reviews/ --input {t}/bad1.json",
         "src/Mod.java:18", True),
        ("a payload that is a JSON list, then a bad post", post.format(write(f"{t}/list.json", "[1, 2]")) + "; "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a body-only review", post.format(write(f"{t}/body.json", json.dumps({"event": "COMMENT", "body": "b"}))),
         None, False),
        ("listing reviews", "gh api repos/o/r/pulls/7/reviews --paginate --jq '.[] | .id'", None, False),
        ("a review's body edited", f"gh api -X PUT repos/o/r/pulls/7/reviews/99 --input {t}/bad1.json", None, False),
        ("a reply in a thread", "gh api repos/o/r/pulls/7/comments/5/replies -f body=ok", None, False),
        ("a post gated on the head, as reviews post", f"H=abc; if [ \"$H\" = abc ]; then gh api "
         f"repos/o/r/pulls/7/reviews --input {t}/bad1.json; else echo moved; fi", "src/Mod.java:18", True),
        ("an explicit GET", f"gh api -X GET repos/o/r/pulls/7/reviews --input {t}/bad1.json", None, False),
        ("an explicit POST", f"gh api --method=POST repos/o/r/pulls/7/reviews --input {t}/bad1.json",
         "src/Mod.java:18", True),
        ("a POST below a review", f"gh api repos/o/r/pulls/7/reviews/99/events --input {t}/bad1.json", None, False),
        ("the 2026-12-13 command, variables and all",
         f"B={t}; R=repos/o/r PEND=$(gh api $R/pulls/7/reviews --paginate --jq '.[] | .id'); pe=$?\n"
         f"gh api $R/pulls/7/reviews --input $B/bad5.json --jq '{{id, state}}' > $B/post-result.json",
         "test/NewTest.java:31", True),
        ("{owner}/{repo} in the endpoint, after a cd from elsewhere", f"cd {t} && gh api "
         f"repos/{{owner}}/{{repo}}/pulls/7/reviews --input bad1.json", "src/Mod.java:18", True, "/"),
        ("a payload written by a heredoc in the same command, bad",
         f"cat > {t}/hd.json <<'EOF'\n" + json.dumps({"comments": [c("src/Mod.java", 30)]}) + "\nEOF\n"
         f"gh api repos/o/r/pulls/7/reviews --input {t}/hd.json", "src/Mod.java:30", True),
        ("a payload written by a heredoc in the same command, good",
         f"cat <<'EOF' > {t}/hd2.json\n" + json.dumps({"comments": [c("src/Mod.java", 11)]}) + "\nEOF\n"
         f"gh api repos/o/r/pulls/7/reviews --input {t}/hd2.json", None, True),
        ("a payload another program writes in the same command",
         f"python3 make.py > {t}/bad1.json && gh api repos/o/r/pulls/7/reviews --input {t}/bad1.json", None, False),
        ("a payload that cannot be read", post.format(f"{t}/missing.json"), None, False),
        ("a payload that is not JSON", post.format(write(f"{t}/junk.json", "{not json")), None, False),
        # every post and every comment is checked, not only those before the first this cannot read (hooks round 12)
        ("a payload that cannot be read, then a bad post", post.format(f"{t}/missing.json") + "; "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a payload that is not JSON, then a bad post", post.format(write(f"{t}/junk2.json", "{not json")) + "; "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a payload written in a way this cannot read, then a bad post", f"jq . {t}/ok1.json > {t}/made.json && "
         + post.format(f"{t}/made.json") + "; " + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a comment on a file with no patch, then a bad one", post.format(payload(
            "nopatch", c("big/Huge.java", 900), c("src/Mod.java", 30))), "src/Mod.java:30", True),
        ("a payload on stdin from a file, bad", f"gh api repos/o/r/pulls/7/reviews --input - < {t}/bad1.json",
         "src/Mod.java:18", True),
        ("a payload on stdin from a file, good, written with no space", f"gh api repos/o/r/pulls/7/reviews --input - "
         f"--jq .id <{t}/ok1.json", None, True),
        ("a payload on stdin from a heredoc, bad", "gh api repos/o/r/pulls/7/reviews --input - <<'EOF'\n"
         + json.dumps({"comments": [c("src/Mod.java", 30)]}) + "\nEOF", "src/Mod.java:30", True),
        ("a payload on stdin from a heredoc, good", "gh api repos/o/r/pulls/7/reviews --input=- <<EOF\n"
         + json.dumps({"comments": [c("src/Mod.java", 11)]}) + "\nEOF", None, True),
        ("a payload on stdin from a heredoc that expands", "gh api repos/o/r/pulls/7/reviews --input - <<EOF\n"
         + json.dumps({"comments": [c("src/Mod.java", 30, body="$X")]}) + "\nEOF", None, False),
        ("a payload piped in", f"cat {t}/bad1.json | gh api repos/o/r/pulls/7/reviews --input -", None, False),
        ("in a heredoc body", f"cat > note.md <<'EOF'\ngh api repos/o/r/pulls/7/reviews --input {t}/bad1.json\nEOF",
         None, False),
        # what the command does to the payload before the post (hooks round 1)
        ("a payload the command only reads first, bad", f"jq . {t}/bad1.json > /dev/null && grep -c line "
         f"{t}/bad1.json && wc -c < {t}/bad1.json && " + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a payload copied away first, bad", f"cp {t}/bad1.json {t}/keep.json && " + post.format(f"{t}/bad1.json"),
         "src/Mod.java:18", True),
        ("a payload copied over", f"cp {t}/ok1.json {t}/bad1.json && " + post.format(f"{t}/bad1.json"), None, False),
        ("a payload copied into its folder", f"cp {t}/new/bad1.json {t}/ && " + post.format(f"{t}/bad1.json"), None,
         False),
        ("a heredoc payload copied over into a folder the command makes", f"mkdir -p {t}/made && cat > "
         f"{t}/made/hd9.json <<'EOF'\n{bad30}\nEOF\ncp {t}/new/hd9.json {t}/made/ && "
         + post.format(f"{t}/made/hd9.json"), None, False),
        ("a payload a script names", f"python3 make.py {t}/bad1.json && " + post.format(f"{t}/bad1.json"), None,
         False),
        ("a payload after a script that does not name it", "python3 make.py && " + post.format(f"{t}/bad1.json"),
         None, False),
        ("a payload after a script, written by a heredoc after it", f"python3 make.py\ncat > {t}/hd5.json <<'EOF'\n"
         f"{bad30}\nEOF\n" + post.format(f"{t}/hd5.json"), "src/Mod.java:30", True),
        ("a payload a heredoc writes to a variable's file, the redirection unspaced", f"F={t}/hd7.json; cat >$F "
         f"<<'EOF'\n{bad30}\nEOF\ngh api repos/o/r/pulls/7/reviews --input $F", "src/Mod.java:30", True),
        ("a heredoc payload then edited by sed", f"cat > {t}/hd3.json <<'EOF'\n{bad30}\nEOF\nsed -i '' s/30/11/ "
         f"{t}/hd3.json && " + post.format(f"{t}/hd3.json"), None, False),
        ("a quoted heredoc's $ is text", f"cat > {t}/hd6.json <<'EOF'\n"
         + json.dumps({"comments": [c("src/Mod.java", 30, body="$X")]}) + "\nEOF\n" + post.format(f"{t}/hd6.json"),
         "src/Mod.java:30", True),
        ("cat given a file writes the file, not its heredoc", f"cat {t}/ok1.json > {t}/cat2.json <<'EOF'\n{bad30}\n"
         f"EOF\n" + post.format(f"{t}/cat2.json"), None, False),
        ("a payload another program's --output= writes", f"gh release download v1 --output={t}/bad1.json; "
         + post.format(f"{t}/bad1.json"), None, False),
        ("a payload copied with -t", f"cp -t {t} {t}/new/bad1.json && " + post.format(f"{t}/bad1.json"), None, False),
        ("a payload copied with --target-directory=", f"cp --target-directory={t} {t}/new/bad1.json && "
         + post.format(f"{t}/bad1.json"), None, False),
        ("a payload a patch fed to git names", f"git apply <<'EOF'\n--- a/bad1.json\n+++ b/bad1.json\nEOF\n"
         + post.format(f"{t}/bad1.json"), None, False),
        ("a git command naming no payload leaves it checked", "git status --short && " + post.format(f"{t}/bad1.json"),
         "src/Mod.java:18", True),
        # each other program in WRITERS too: taken out of it, the program is one this hook cannot read, and the payload
        # after it goes unchecked (hooks round 8; round 7's checks reached only cp, tee and git)
        ("an mv naming no payload leaves it checked", f"mv {t}/a.txt {t}/b.txt && "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("an ln naming no payload leaves it checked", f"ln -s {t}/a.txt {t}/c.txt && "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("an install naming no payload leaves it checked", f"install -m 644 {t}/a.txt {t}/d.txt && "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a sed naming no payload leaves it checked", f"sed -n 1p {t}/a.txt && "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("an rm naming no payload leaves it checked", f"rm -f {t}/a.txt && "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a touch naming no payload leaves it checked", f"touch {t}/stamp && "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a chmod naming no payload leaves it checked", f"chmod 644 {t}/a.txt && "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("an mkdir naming no payload leaves it checked", f"mkdir -p {t}/made && "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a sort naming no payload leaves it checked", f"sort -o {t}/s.txt {t}/a.txt && "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a curl naming no payload leaves it checked", "curl -sI https://example.org/ && "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a wget naming no payload leaves it checked", f"wget -q -O {t}/page.html https://example.org/ && "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a group's output to another file", f"{{ echo a; }} > {t}/log.txt; " + post.format(f"{t}/bad1.json"),
         "src/Mod.java:18", True),
        ("a payload piped in, then a bad post", f"cat {t}/ok1.json | gh api repos/o/r/pulls/7/reviews --input -; "
         + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a heredoc appended to the payload", f"cat >> {t}/ok1.json <<'EOF'\n{bad30}\nEOF\n"
         + post.format(f"{t}/ok1.json"), None, False),
        ("a descriptor duplicated is not a file written", f"cd {t}/sub && echo x 2>&1 && " + post.format(
            os.path.basename(write(f"{t}/sub/1", json.dumps({"comments": [c("src/Mod.java", 18)]})))),
         "src/Mod.java:18", True),
        ("--method=PUT", f"gh api --method=PUT repos/o/r/pulls/7/reviews --input {t}/bad1.json", None, False),
        ("a heredoc payload that expands", f"X=y; cat > {t}/hd4.json <<EOF\n"
         + json.dumps({"comments": [c("src/Mod.java", 30, body="$X")]}) + "\nEOF\n" + post.format(f"{t}/hd4.json"),
         None, False),
        ("a payload tee writes from a heredoc", f"tee {t}/tee.json > /dev/null <<'EOF'\n{bad30}\nEOF\n"
         + post.format(f"{t}/tee.json"), "src/Mod.java:30", True),
        ("a payload tee appends to", f"tee -a {t}/bad1.json <<'EOF'\n{bad30}\nEOF\n" + post.format(f"{t}/bad1.json"),
         None, False),
        ("a payload a group's output writes", f"{{ echo a; echo b; }} > {t}/bad1.json; "
         + post.format(f"{t}/bad1.json"), None, False),
        ("a payload another program's -o writes", f"gh release download v1 -O {t}/bad1.json; "
         + post.format(f"{t}/bad1.json"), None, False),
        # how the post is written
        ("continued lines", f"gh api repos/o/r/pulls/7/reviews \\\n  --input {t}/bad1.json", "src/Mod.java:18", True),
        ("behind env -u", f"env -u GH_PAGER gh api repos/o/r/pulls/7/reviews --input {t}/bad1.json", "src/Mod.java:18",
         True),
        ("behind /usr/bin/env and an assignment", "/usr/bin/env GH_PAGER=cat " + post.format(f"{t}/bad1.json"),
         "src/Mod.java:18", True),
        ("-XGET written attached", f"gh api -XGET repos/o/r/pulls/7/reviews --input {t}/bad1.json", None, False),
        ("-XPUT written attached", f"gh api -XPUT repos/o/r/pulls/7/reviews --input {t}/bad1.json", None, False),
        ("-XPOST written attached", f"gh api -XPOST repos/o/r/pulls/7/reviews --input {t}/bad1.json",
         "src/Mod.java:18", True),
        ("a post inside bash -c", f"bash -c 'gh api repos/o/r/pulls/7/reviews --input {t}/bad1.json'",
         "src/Mod.java:18", True),
        ("a post in a heredoc fed to bash", f"bash <<'EOF'\ngh api repos/o/r/pulls/7/reviews --input {t}/bad1.json"
         f"\nEOF", "src/Mod.java:18", True),
        ("a post after a loop, an if, a group and a case", f"for f in {t}/bad1.json; do test -s $f; done; if [ -s x ]; "
         f"then echo x; fi; {{ echo a; }}; case y in y) echo y;; esac; " + post.format(f"{t}/bad1.json"),
         "src/Mod.java:18", True),
        ("a file comment that also gives a line", post.format(payload("ok12", c("src/Mod.java", 18,
                                                                                 subject_type="file"))), None, True),
        # the script a shell runs, read as review-guards.py reads it
        ("a post inside a script the command writes and runs", f"cat > {t}/gen/post.sh <<'EOF'\n"
         + post.format(f"{t}/bad1.json") + f"\nEOF\nbash {t}/gen/post.sh", "src/Mod.java:18", True),
        ("a payload after a script that only prints", f"cat > {t}/gen/note.sh <<'EOF'\necho checking\nEOF\n"
         f"bash {t}/gen/note.sh && " + post.format(f"{t}/bad1.json"), "src/Mod.java:18", True),
        ("a payload a script writes another way before the post", f"cat > {t}/gen/mk.sh <<'EOF'\npython3 make.py > "
         f"{t}/bad1.json\nEOF\nbash {t}/gen/mk.sh && " + post.format(f"{t}/bad1.json"), None, False),
        # the post's address as gh also takes it, and a command substituted before it
        ("a post to the API's full address", f"gh api https://api.github.com/repos/o/r/pulls/7/reviews --input "
         f"{t}/bad1.json", "src/Mod.java:18", True),
        ("a post whose address carries a query", f"gh api 'repos/o/r/pulls/7/reviews?per_page=1' --input "
         f"{t}/bad1.json", "src/Mod.java:18", True),
        ("a post to another host's API is not checked", f"gh api https://ghe.example.com/api/v3/repos/o/r/pulls/7/"
         f"reviews --input {t}/bad1.json", None, False),
        ("a post after a command substituted into it", f"gh api --jq $(echo .id) repos/o/r/pulls/7/reviews"
         f" --input {t}/bad1.json", "src/Mod.java:18", True),
        ("a post inside a $(...) whose payload path uses a variable the command assigned",
         f"T={t}; R=$(gh api repos/o/r/pulls/7/reviews --input $T/bad1.json --jq .id)", "src/Mod.java:18", True),
        ("a post inside a double-quoted $(...)",
         f"T={t}; R=\"$(gh api repos/o/r/pulls/7/reviews --input $T/bad1.json --jq .id)\"", "src/Mod.java:18", True),
        ("a post inside a double-quoted backquote, its \\\" read as bash reads it",
         f"R=\"`gh api repos/o/r/pulls/7/reviews --input \\\"{t}/bad1.json\\\" --jq .id`\"", "src/Mod.java:18", True),
        # a redirection ends the word before it, as in bash (hooks round 3)
        ("a post whose output is redirected with no blank before >", f"gh api repos/o/r/pulls/7/reviews --input "
         f"{t}/bad1.json>{t}/out.txt", "src/Mod.java:18", True),
        # a post to a host other than the one the files request goes to is not checked (hooks round 3)
        ("a post naming another host with --hostname", f"gh api --hostname ghe.example repos/o/r/pulls/7/reviews "
         f"--input {t}/bad1.json", None, False),
        ("a post naming another host with --hostname=", f"gh api --hostname=ghe.example repos/o/r/pulls/7/reviews "
         f"--input {t}/bad1.json", None, False),
        ("a post with GH_HOST set to another host before it", "GH_HOST=ghe.example " + post.format(f"{t}/bad1.json"),
         None, False),
        ("a post with GH_HOST exported earlier in the command", "export GH_HOST=ghe.example; "
         + post.format(f"{t}/bad1.json"), None, False),
        ("a post whose --hostname is a command's output", f"gh api --hostname $(echo github.com) repos/o/r/pulls/7/"
         f"reviews --input {t}/bad1.json", None, False),
        ("a post naming github.com with --hostname is checked", f"gh api --hostname github.com repos/o/r/pulls/7/"
         f"reviews --input {t}/bad1.json", "src/Mod.java:18", True),
        # rules the refuter's own mutations of hooks round 4 found with no check: a host name in any case is that host,
        # stdin is the last file it is redirected from, a line's digits may have blanks around them, and a comment
        # giving a line is checked by it though it gives a position too
        ("a post naming github.com in capitals is checked", f"gh api --hostname GitHub.com repos/o/r/pulls/7/reviews "
         f"--input {t}/bad1.json", "src/Mod.java:18", True),
        ("of two files stdin is redirected from, the last is the payload",
         f"gh api repos/o/r/pulls/7/reviews --input - < {t}/ok1.json < {t}/bad1.json", "src/Mod.java:18", True),
        ("a line as a digit string with blanks around it is that line",
         post.format(payload("ok-blanks", c("src/Mod.java", " 45 "))), None, True),
        ("a comment giving a position and a line is checked by its line", post.format(payload(
            "bad-position", {"path": "src/Mod.java", "position": 3, "line": 18, "body": "x"})),
         "src/Mod.java:18", True),
        # gh's one-letter flags run together, read as its flag parser reads them, and the GH_REPO the post is given,
        # which its {owner}/{repo} resolve to (hooks round 4)
        ("a payload cat >| writes from a heredoc", f"cat >| {t}/hd8.json <<'EOF'\n{bad30}\nEOF\n"
         + post.format(f"{t}/hd8.json"), "src/Mod.java:30", True),
        ("-iX POST before the endpoint", f"gh api -iX POST repos/o/r/pulls/7/reviews --input {t}/bad1.json",
         "src/Mod.java:18", True),
        ("-X=POST", f"gh api -X=POST repos/o/r/pulls/7/reviews --input {t}/bad1.json", "src/Mod.java:18", True),
        ("-i=true is -i with its value", f"gh api -i=true repos/o/r/pulls/7/reviews --input {t}/bad1.json",
         "src/Mod.java:18", True),
        ("-iXGET is no post", f"gh api repos/o/r/pulls/7/reviews -iXGET --input {t}/bad1.json", None, False),
        ("-iX GET after the endpoint is no post", f"gh api repos/o/r/pulls/7/reviews -iX GET --input {t}/bad1.json",
         None, False),
        ("a one-letter flag's value is the next word as written", f"gh api -q -XGET repos/o/r/pulls/7/reviews "
         f"--input {t}/bad1.json", "src/Mod.java:18", True),
        ("a long flag's value is taken as written", f"gh api --jq -XGET repos/o/r/pulls/7/reviews --input "
         f"{t}/bad1.json", "src/Mod.java:18", True),
        ("a header joined to -H is no endpoint", f"gh api -HAccept:x repos/o/r/pulls/7/reviews --input {t}/bad1.json",
         "src/Mod.java:18", True),
        # each gh flag that takes a value takes the next word, none of them the endpoint (hooks round 7: twelve of
        # VALUED's seventeen could be taken out of it with no check going red)
        ("every flag taking a value, before the endpoint, takes its own", "gh api --method POST -H 'A: x' --header "
         "'B: y' -f a=1 --raw-field b=2 -F c=3 --field d=4 -t '{{.id}}' --template '{{.id}}' -p corsair --preview "
         f"baptiste --cache 1h repos/o/r/pulls/7/reviews --input {t}/bad1.json", "src/Mod.java:18", True),
        ("GH_REPO given to the post resolves {owner}/{repo}, good", "GH_REPO=o/other gh api "
         "'repos/{owner}/{repo}/pulls/7/reviews' --input " + payload("other-ok", c("src/Other.java", 2)), None, True),
        ("GH_REPO given to the post resolves {owner}/{repo}, bad", "GH_REPO=o/other gh api "
         "'repos/{owner}/{repo}/pulls/7/reviews' --input " + payload("other-bad", c("src/Other.java", 9)),
         "comment 1 (src/Other.java:9 RIGHT): the line is outside the diff's hunks (RIGHT ranges: 1-4)", True),
        ("GH_REPO exported before the post", "export GH_REPO=o/other; gh api 'repos/{owner}/{repo}/pulls/7/reviews' "
         f"--input {t}/other-ok.json", None, True),
        ("GH_REPO given to another command is not the post's", "GH_REPO=o/other true; gh api "
         f"'repos/{{owner}}/{{repo}}/pulls/7/reviews' --input {t}/other-ok.json", "src/Other.java is not a file", True),
        # a line's value is what counts: GitHub's acceptance of 45.0, or of "45", is unchecked (hooks round 4)
        ("a line written 45.0 is line 45", post.format(payload("ok16", c("src/Mod.java", 45.0))), None, True),
        ("a line written 18.0 outside the hunks", post.format(payload("bad10", c("src/Mod.java", 18.0))),
         "comment 1 (src/Mod.java:18.0 RIGHT): the line is outside the diff's hunks", True),
        ("a line that is no whole number", post.format(payload("bad11", c("src/Mod.java", 11.5))),
         "comment 1 (src/Mod.java:11.5 RIGHT): the line is not a whole number", True),
        ("a line given as true is no line", post.format(payload("bad12", c("src/Mod.java", True))),
         "comment 1 (src/Mod.java:True RIGHT): the line is not a whole number", True),
        ("a span whose start is no whole number", post.format(payload("bad13", c("src/Mod.java", 12, start_line="x"))),
         "the line is not a whole number", True),
        # Q5: a span's start given as null, and a payload pinned to a commit
        ("a start_line of null is no span", post.format(payload("ok15", c("src/Mod.java", 11, start_line=None))),
         None, True),
        ("a payload with a commit_id is checked against the head's files", post.format(write(
            f"{t}/pinned.json", json.dumps({"commit_id": "0" * 40, "comments": [c("src/Mod.java", 18)]}))),
         "src/Mod.java:18", True),
        # a script run again does again, in its place, what it did: the payload is the one written last, and a post a
        # script makes again is checked as the command then leaves the payload (hooks round 5: round 4 listed a text
        # read again once, and lost the order of its writes)
        ("a payload scripts write in turn is the one written last, by a script run again",
         f"bash {g}/good.sh; bash {g}/bad.sh; bash {g}/good.sh; " + post.format(turn), None, True),
        ("a payload a script run again writes bad is refused",
         f"bash {g}/bad.sh; bash {g}/good.sh; bash {g}/bad.sh; " + post.format(turn), "src/Mod.java:18", True),
        ("a post a script makes again is checked as the payload then is",
         f"bash {g}/good.sh; bash {g}/post.sh; bash {g}/bad.sh; bash {g}/post.sh", "src/Mod.java:18", True),
        ("a payload after a script run again that runs a program this cannot read is not checked",
         f"bash {g}/opaque.sh; bash {g}/good.sh; bash {g}/opaque.sh; " + post.format(turn), None, False),
        ("a payload written between two runs of a script run again that runs a program this cannot read",
         f"bash {g}/opaque.sh; bash {g}/opaque.sh; cat > {turn} <<'EOF'\n{bad30}\nEOF\nbash {g}/opaque.sh; "
         + post.format(turn), None, False),
        ("a heredoc payload then a program this cannot read", f"cat > {t}/hd8.json <<'EOF'\n{bad30}\nEOF\n"
         "python3 make.py && " + post.format(f"{t}/hd8.json"), None, False),
        # a line is a whole number only in the digits 0 to 9: "²" is a digit to str.isdigit() and no int (hooks round 5)
        ("a line of a digit that int() cannot read is no whole number", post.format(payload(
            "bad14", c("src/Mod.java", "\u00b2"))), "comment 1 (src/Mod.java:\u00b2 RIGHT): the line is not a whole "
         "number", True),
        # rules the docstring states that no check covered (hooks round 5)
        ("a start_side in lower case", post.format(payload(
            "ok17", c("src/Mod.java", 43, "RIGHT", start_line=40, start_side="left"))), None, True),
        # rules no check covered (hooks round 6): the refuter's mutants survived the first two, and the last two are
        # the side the docstring now states. A script run again that writes another file leaves the payload as the
        # command wrote it before; cp's options are no source; and a side other than LEFT, BOTH or an empty one, is
        # read as RIGHT
        ("a payload written before a script run again that writes another file keeps its state",
         f"cat > {turn} <<'EOF'\n{bad30}\nEOF\nbash {g}/other.sh; bash {g}/other.sh; " + post.format(turn),
         "src/Mod.java:30", True),
        ("a payload copied over with cp -p", f"cp -p {t}/ok1.json {t}/bad1.json && " + post.format(f"{t}/bad1.json"),
         None, False),
        ("a side of BOTH is read as RIGHT", post.format(payload("ok18", c("src/Mod.java", 45, "BOTH"))), None, True),
        ("an empty side is read as RIGHT", post.format(payload(
            "bad15", {"path": "src/Mod.java", "line": 18, "side": "", "body": "x"})), "(src/Mod.java:18 RIGHT)", True),
    ]
    failed = 0
    for name, command, refused, fetched, *cwd in cases:
        try:
            got, calls = hook(command, *cwd)
            ok = (got is None if refused is None else (got is not None and refused in got)) and bool(calls) == fetched
            detail = f"got {'nothing' if got is None else repr(got[:150])}, {len(calls)} gh call(s)"
        except Exception as ex:  # a crash fails the case
            ok, detail = False, f"crashed: {ex}"
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {detail}"))
    def check(name, ok, detail):
        print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {detail}"))
        return not ok

    # the files request runs in the command's directory, with --paginate
    got, calls = hook(f"cd {t}/sub && gh api repos/{{owner}}/{{repo}}/pulls/7/reviews --input ../bad1.json", "/")
    where = [line.split("\t") for line in calls]
    failed += check("the files request runs in the command's directory, every page of it",
                    got is not None and len(where) == 1 and where[0][0] == os.path.realpath(f"{t}/sub")
                    and "--paginate" in where[0][1].split(), f"got {got and got[:80]!r}, calls {calls}")
    # two posts on one PR fetch its files once
    got, calls = hook(post.format(f"{t}/ok1.json") + " && " + post.format(f"{t}/ok2.json"))
    failed += check("two posts on one PR fetch its files once", got is None and len(calls) == 1,
                    f"got {got and got[:80]!r}, {len(calls)} gh call(s)")
    # a text read again stands as one run where it runs again, and each is gone through once: before round 5's
    # order-keeping reading, 3,000 runs of a 57,000-line script before a post took no longer (hooks round 5). It runs
    # with the hook's default timeout, 30 s: in the 3 s the other checks give it, a correct hook ran out of time while
    # copies of this test ran at once (hooks round 7)
    write(f"{g}/wide.sh", "echo x\n" * 57000)
    began = time.monotonic()
    try:
        got, calls = hook("; ".join([f"bash {g}/wide.sh"] * 3000) + f"; bash {g}/bad.sh; " + post.format(turn),
                          env={"REVIEW_ANCHOR_CHECK_TIMEOUT": "30"})
        took = time.monotonic() - began
        ok, detail = got is not None and "src/Mod.java:18" in got and took < 45, f"{took:.1f} s, got {got!r:.80}"
    except Exception as ex:  # a crash, or no answer in 60 s
        ok, detail = False, f"crashed: {ex}"
    failed += check("a post after a 400 KB script run 3,000 times is judged within the hook's timeout", ok, detail)
    # the posts in a command share one deadline: the second PR's files arrive after it, so its post goes through
    began = time.monotonic()
    got, calls = hook(post.format(f"{t}/ok1.json") + " && " + post.format(f"{t}/bad1.json").replace("/7/", "/8/"),
                      env={"FAKE_GH_SLEEP": "2", "REVIEW_ANCHOR_CHECK_TIMEOUT": "3"})
    took = time.monotonic() - began
    failed += check("the posts in a command share one deadline", got is None and took < 4.5,
                    f"got {got and got[:80]!r} after {took:.1f} s")
    # a fetch that runs past the deadline leaves the PRs already fetched to be checked
    got, calls = hook(post.format(f"{t}/ok1.json") + " && " + post.format(f"{t}/bad1.json").replace("/7/", "/8/")
                      + " && " + post.format(f"{t}/bad1.json"),
                      env={"FAKE_GH_SLOW_PR": "8:6", "REVIEW_ANCHOR_CHECK_TIMEOUT": "2"})
    failed += check("a fetch past the deadline still lets an already fetched PR's post be checked",
                    got is not None and "on PR 7's diff" in got and "src/Mod.java:18" in got and len(calls) == 2,
                    f"got {got and got[:80]!r}, {len(calls)} gh call(s)")
    # a refusal names only the ranges nearest each bad line
    got, calls = hook(post.format(payload("many", c("big/Many.java", 1505))), env={"FAKE_GH_FILES": many})
    failed += check("a refusal on a file of 300 hunks names the 6 nearest", got is not None and "(the 6 RIGHT ranges "
                    "nearest it, of 300: 1481-1482, 1491-1492, 1501-1502, 1511-1512, 1521-1522, 1531-1532)" in got
                    and len(got) < 1500, f"got {got and got[:300]!r}")
    got, calls = hook(post.format(payload("many2", c("big/Many.java", 1505, start_line=1495))),
                      env={"FAKE_GH_FILES": many})
    failed += check("a span's nearest ranges are those nearest its last line", got is not None and "the span is not "
                    "inside one hunk (the 6 RIGHT ranges nearest it, of 300: 1481-1482, 1491-1492" in got,
                    f"got {got and got[:300]!r}")
    # gh's output read whole: a patch holding U+2028 or U+0085, which a JSON line may carry unescaped
    got, calls = hook(post.format(f"{t}/bad1.json"), env={"FAKE_GH_FILES": sep})
    failed += check("a patch holding U+2028 and U+0085 leaves the files readable", got is not None
                    and "src/Mod.java:18" in got, f"got {got and got[:80]!r}, {len(calls)} gh call(s)")
    # a post whose host is the one GH_HOST in the hook's own environment names: the files request goes there too
    got, calls = hook(post.format(f"{t}/bad1.json"), env={"GH_HOST": "ghe.example"})
    failed += check("with GH_HOST in the session's environment, a post naming no host is checked", got is not None
                    and "src/Mod.java:18" in got, f"got {got and got[:80]!r}, {len(calls)} gh call(s)")
    got, calls = hook(f"gh api --hostname ghe.example repos/o/r/pulls/7/reviews --input {t}/bad1.json",
                      env={"GH_HOST": "ghe.example"})
    failed += check("with GH_HOST in the session's environment, a post naming that host is checked", got is not None
                    and "src/Mod.java:18" in got, f"got {got and got[:80]!r}, {len(calls)} gh call(s)")
    # GitHub lists at most 3,000 of a PR's files: past that, a file missing from the list may be in the PR
    def listed(n):  # FILES and generated added files, n in all
        return "".join(json.dumps(f) + "\n" for f in FILES) + "".join(json.dumps(
            {"filename": f"gen/F{k}.java", "previous_filename": None, "status": "added", "patch": "@@ -0,0 +1 @@\n+x"})
            + "\n" for k in range(n - len(FILES)))
    capped, under = write(f"{t}/capped.jsonl", listed(3000)), write(f"{t}/under.jsonl", listed(2999))
    got, calls = hook(post.format(payload("capped1", c("src/Later.java", 5), c("src/Mod.java", 11))),
                      env={"FAKE_GH_FILES": capped})
    failed += check("a file missing from a list of 3,000 is not called no file of the PR", got is None
                    and len(calls) == 1, f"got {got and got[:80]!r}, {len(calls)} gh call(s)")
    got, calls = hook(post.format(payload("capped2", c("src/Later.java", 5), c("src/Mod.java", 18),
                                          c("test/OldTest.java", 5))), env={"FAKE_GH_FILES": capped})
    failed += check("a list of 3,000 still checks the files it holds, and names a renamed file's old name",
                    got is not None and "src/Mod.java:18" in got and "src/Later.java" not in got
                    and "renamed file's old name; use its new one, test/NewTest.java" in got, f"got {got and got!r}")
    got, calls = hook(post.format(payload("capped3", c("src/Later.java", 5))), env={"FAKE_GH_FILES": under})
    failed += check("a file missing from a list of 2,999 is no file of the PR", got is not None
                    and "src/Later.java is not a file of this PR" in got, f"got {got and got[:160]!r}")
    # gh failing after printing a page: what it printed is not the PR's files
    got, calls = hook(post.format(payload("ok14", c("src/New.java", 3))), env={"FAKE_GH_EXIT": "1",
                                                                              "FAKE_GH_PAGES": "1"})
    failed += check("gh failing after printing a page lets the post through", got is None and len(calls) == 1,
                    f"got {got and got[:80]!r}, {len(calls)} gh call(s)")
    # the budget's default, 30 s, with no REVIEW_ANCHOR_CHECK_TIMEOUT
    got, calls = hook(post.format(f"{t}/bad1.json"), env={"REVIEW_ANCHOR_CHECK_TIMEOUT": None, "FAKE_GH_SLEEP": "3"},
                      clock=29)
    failed += check("by default, 29 s gone leaves too little for a 3 s fetch", got is None and len(calls) == 1,
                    f"got {got and got[:80]!r}, {len(calls)} gh call(s)")
    got, calls = hook(post.format(f"{t}/bad1.json"), env={"REVIEW_ANCHOR_CHECK_TIMEOUT": None}, clock=25)
    failed += check("by default, 25 s gone still leaves time for a quick fetch", got is not None
                    and "src/Mod.java:18" in got, f"got {got and got[:80]!r}, {len(calls)} gh call(s)")
    # a GH_REPO in the hook's own environment is the post's too: gh resolves both requests' {owner}/{repo} to it
    got, calls = hook(f"gh api 'repos/{{owner}}/{{repo}}/pulls/7/reviews' --input {t}/other-bad.json",
                      env={"GH_REPO": "o/other"})
    failed += check("with GH_REPO in the session's environment, {owner}/{repo} resolve to it", got is not None
                    and "src/Other.java:9 RIGHT): the line is outside" in got, f"got {got and got[:120]!r}")
    got, calls = hook("GH_REPO=o/other gh api 'repos/{owner}/{repo}/pulls/7/reviews' --input " + f"{t}/other-bad.json")
    failed += check("a refusal's files command carries the GH_REPO the post was given", got is not None
                    and "(`GH_REPO=o/other gh api repos/{owner}/{repo}/pulls/7/files --paginate" in got,
                    f"got {got and got[-260:]!r}")
    # the files request is given the GH_REPO the post is given, whatever gh reads it for
    got, calls = hook(f"GH_REPO=o/x gh api repos/o/r/pulls/7/reviews --input {t}/bad1.json")
    failed += check("a post naming its repo gives its files request the GH_REPO it was given", got is not None
                    and "src/Mod.java:18" in got and [c.split("\t")[2:] for c in calls] == [["o/x"]],
                    f"got {got and got[:80]!r}, calls {calls}")
    got, calls = hook(f"gh api 'repos/{{owner}}/{{repo}}/pulls/7/reviews' --input {t}/ok1.json && GH_REPO=o/other "
                      f"gh api 'repos/{{owner}}/{{repo}}/pulls/7/reviews' --input {t}/other-bad.json")
    failed += check("two posts on one PR, one given GH_REPO, are each checked against their own files",
                    got is not None and "src/Other.java:9 RIGHT): the line is outside" in got and len(calls) == 2,
                    f"got {got and got[:120]!r}, {len(calls)} gh call(s)")
    extra = [
        ("gh fails: the post goes through", lambda: hook(post.format(f"{t}/bad1.json"), env={"FAKE_GH_EXIT": "1"})),
        ("gh too slow: the post goes through", lambda: hook(post.format(f"{t}/bad1.json"), env={"FAKE_GH_SLEEP": "6"})),
        ("stdin that is not JSON", lambda: hook(None, raw="not json")),
        ("no command", lambda: hook(None, raw='{"tool_input": {}}')),
    ]
    for name, run in extra:
        try:
            ok = run()[0] is None
        except Exception as ex:
            ok = False
            print(f"     {ex}")
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}: nothing, exit 0")
    # The private list (REVIEW_PRIVATE_LIST): a write whose text names a listed PR, or its key, is refused; a bare
    # number is read against the repository written to, and on the listed PR itself only its key is refused
    plist = write(f"{t}/PRS", "https://github.com/o/r/pull/901 SEC-9\n"
                              "https://github.com/o/openmrs-module-secret/pull/77 GHSA-ab12-cd34-ef56\n"
                              "https://github.com/o/openmrs-thing/pull/66 SEC-66\n")
    pe = {"REVIEW_PRIVATE_LIST": plist}
    note = write(f"{t}/note.md", "Same as pr901, which fixed it.\n")
    reply1 = write(f"{t}/reply1.json", json.dumps({"body": "Same as pr901."}))
    repo_file = write(f"{t}/repo.txt", "o/other\n")
    write(f"{t}/p901.json", json.dumps({"event": "COMMENT", "body": "As #901 does.", "comments": []}))
    reviews = "gh api repos/{}/pulls/{}/reviews --input " + f"{t}/{{}}.json"
    gq = write(f"{t}/gq.json", json.dumps({"query": 'mutation{addComment(input:{subjectId:"X",body:"#901"})'
                                                    '{clientMutationId}}'}))
    mg = write(f"{t}/m.graphql", "mutation($b:String!){x(b:$b){y}}")
    r3, r3c, r3w = (os.path.dirname(write(f"{t}/{d}/body.md", body)) for d, body in (
        ("r3", "Tracked in SEC-9.\n"), ("r3c", "Done.\n"), ("r3w", "Same as pr901.\n")))
    write(f"{r3}/reply-1.json", json.dumps({"body": "Same as pr901."}))
    write(f"{r3}/reply-2.json", json.dumps({"body": "Done."}))
    write(f"{r3}/b.json", json.dumps({"body": "As #901 does."}))
    for n in (1, 2):
        write(f"{r3c}/reply-{n}.json", json.dumps({"body": "Done."}))
    write(f"{r3w}/x.json", json.dumps({"body": "Same as pr901."}))
    write(f"{r3}/key.json", json.dumps({"pr901": "x"}))
    with open(f"{r3}/latin1.md", "wb") as f:
        f.write("Caf\u00e9: tracked in SEC-9.\n".encode("latin-1"))  # no UTF-8
    odd = "x=\"$(cat <<'EOF'\none \" quote\nEOF\n)\"; "  # a command the reader cannot split into words
    badlist = f"{t}/bad-list"
    with open(badlist, "wb") as f:
        f.write(b"\xff\xfe https://github.com/o/r/pull/901 SEC-9\n")  # no UTF-8
    private = [
        ("a review on o/r naming #901", reviews.format("o/r", 7, "p901"), {}, "'#901'"),
        ("the same review on o/other, where #901 is o/other's", reviews.format("o/other", 7, "p901"), {}, None),
        ("a review on o/other naming o/r#901",
         reviews.format("o/other", 7, write(f"{t}/x1.json", json.dumps({"body": "As o/r#901 does."}))[:-5]
                        .rsplit("/", 1)[1]), {}, "'o/r#901'"),
        ("an inline comment on o/other with o/r's address for 901",
         reviews.format("o/other", 7, write(f"{t}/x2.json", json.dumps({"body": "", "comments": [dict(
             c("src/Other.java", 2), body="See https://github.com/o/r/pull/901/files")]}))[:-5].rsplit("/", 1)[1]),
         {}, "o/r/pull/901"),
        ("a reply naming the key SEC-9", "gh api repos/o/r/pulls/7/comments/55/replies -f body='Tracked in SEC-9.'",
         {}, "'SEC-9'"),
        ("a reply naming SEC-90, which is not listed",
         "gh api repos/o/r/pulls/7/comments/55/replies -f body='Tracked in SEC-90.'", {}, None),
        ("an edit naming the advisory id, in lower case",
         "gh api -X PATCH repos/o/other/pulls/comments/5 -f body='see ghsa-ab12-cd34-ef56'", {}, "ghsa-ab12"),
        ("a review on PR 901 itself naming #901", reviews.format("o/r", 901, "p901"), {}, None),
        ("a reply on PR 901 itself naming its key",
         "gh api repos/o/r/pulls/901/comments/3/replies -f body='Fixes SEC-9'", {}, "'SEC-9'"),
        ("a review on o/r naming secret#77, the listed PR's short repository name",
         reviews.format("o/r", 7, write(f"{t}/x3.json", json.dumps({"body": "like secret#77"}))[:-5]
                        .rsplit("/", 1)[1]), {}, "secret#77"),
        ("a review on o/r naming #77, which is o/r's own 77", reviews.format("o/r", 7, write(
            f"{t}/x4.json", json.dumps({"body": "like #77"}))[:-5].rsplit("/", 1)[1]), {}, None),
        ("a payload whose #901 follows a newline, escaped in its JSON", reviews.format("o/r", 7, write(
            f"{t}/x5.json", json.dumps({"body": "first\n#901 too"}))[:-5].rsplit("/", 1)[1]), {}, "'#901'"),
        ("gh pr comment with -R and a body naming PR 901",
         "gh pr comment 7 -R o/r --body 'PR 901 does the same'", {}, "PR 901"),
        ("gh pr comment with a body file naming pr901, its repository unknown", f"gh pr comment 7 --body-file {note}",
         {}, "pr901"),
        ("the same with GH_REPO o/other", f"gh pr comment 7 --body-file {note}", {"GH_REPO": "o/other"}, None),
        ("a read of PR 901", "gh api repos/o/r/pulls/901 --jq .title", {}, None),
        ("a payload file python3 may rewrite in the same command is read as it is now too",
         f"cd {t} && python3 make.py && " + reviews.format("o/r", 7, "p901"), {}, "'#901'"),
        ("a body file posted after mvn ran in the same command, read as it is now",
         f"cd {t} && mvn -q test && gh pr comment 7 -R o/r --body-file {note}", {}, "'pr901'"),
        ("a body a double-quoted $(cat $S/FILE) gives, S assigned",
         f'S={r3}; gh pr comment 7 -R o/r --body "$(cat $S/body.md)"', {}, "'SEC-9'"),
        ("a body file under ${S?}, S assigned", f'S={r3}; gh pr comment 7 -R o/r --body-file "${{S?}}/body.md"', {},
         "'SEC-9'"),
        ("a payload a function's argument names",
         f"post() {{ gh api repos/o/r/pulls/7/comments/55/replies --input {r3}/reply-$1.json; }}; post 1", {},
         "'pr901'"),
        ("the same where that file names nothing listed",
         f'S={r3c}; gh pr comment 7 -R o/r --body "$(cat $S/body.md)"', {}, None),
        ("a body an unquoted $(cat $S/FILE) gives, S assigned",
         f"S={r3}; gh pr comment 7 -R o/r --body $(cat $S/body.md)", {}, "'SEC-9'"),
        ("a body a variable holds that a double-quoted $(cat \"$S/FILE\") gave",
         f'S={r3}; B="$(cat "$S/body.md")"; gh pr comment 7 -R o/r --body "$B"', {}, "'SEC-9'"),
        ("S given another folder after B took its body: the file read is the one S named then",
         f'S={r3}; B="$(cat $S/body.md)"; S={r3c}; gh pr comment 7 -R o/r --body "$B"', {}, "'SEC-9'"),
        ("an sh -c string's $(cat $S/FILE), S the outer shell's",
         f'S={r3}; bash -c "gh pr comment 7 -R o/r --body \\"$(cat $S/body.md)\\""', {}, "'SEC-9'"),
        ("a GraphQL mutation a double-quoted $(printf ...) gives",
         "gh api graphql -f query=\"$(printf 'mutation{a(b:SEC-9)}')\"", {}, "'SEC-9'"),
        ("a GraphQL query a double-quoted $(printf ...) gives is no write",
         "gh api graphql -f query=\"$(printf 'query{a(b:SEC-9)}')\"", {}, None),
        ("a GraphQL mutation naming #901, its repository unknown",
         "gh api graphql -f query='mutation($b:String!){addComment(input:{subjectId:\"X\",body:$b}){clientMutationId}}'"
         " -f b='#901 again'", {}, "'#901'"),
        ("a GraphQL query naming #901", "gh api graphql -f query='{search(query:\"repo:o/r #901\", type:ISSUE, "
                                        "first:1){issueCount}}'", {}, None),
        ("no private list: nothing refused", reviews.format("o/r", 7, "p901"),
         {"REVIEW_PRIVATE_LIST": f"{t}/missing"}, None),
        ("an issue comment naming #901", "gh api repos/o/r/issues/7/comments -f body='see #901'", {}, "'#901'"),
        ("a heredoc payload naming #901",
         "gh api repos/o/r/pulls/7/reviews --input - <<'EOF'\n{\"body\": \"#901\"}\nEOF", {}, "'#901'"),
        ("a title naming #901", "gh pr create -R o/r --title 'Port of #901' --body x", {}, "'#901'"),
        ("#9010 and x#901 are no name of 901", "gh api repos/o/r/issues/7/comments -f body='#9010 and x#901'", {},
         None),
        # round 1 of 2026-12-24's refutation: the forms of body on record that went unread, and the rest of the reach
        ("a body $(cat <<'EOF' ...) gives, a quoted phrase in it, naming #901",
         "gh pr comment 7 -R o/r --body \"$(cat <<'EOF'\nIt says \"two words\", as #901 did.\nEOF\n)\"", {},
         "'#901' (in the whole command"),
        ("the same naming nothing", "gh pr comment 7 -R o/r --body \"$(cat <<'EOF'\nIt says \"done\".\nEOF\n)\"",
         {}, None),
        ("--body \"$(cat FILE)\", the file naming pr901", f"gh pr comment 7 -R o/r --body \"$(cat {note})\"", {},
         "'pr901'"),
        ("-f body=\"$(cat FILE)\"", f"gh api repos/o/r/issues/7/comments -f body=\"$(cat {note})\"", {}, "'pr901'"),
        ("--body \"$(<FILE)\"", f"gh pr comment 7 -R o/r --body \"$(<{note})\"", {}, "'pr901'"),
        ("--body $(cat FILE), unquoted", f"gh pr comment 7 -R o/r --body $(cat {note})", {}, "'pr901'"),
        ("a repository in variables the command does not set", "gh api repos/$O/$R/issues/7/comments -f body='#901'",
         {}, "'#901'"),
        ("-R \"$REPO\", not set by the command", "gh pr comment 7 -R \"$REPO\" --body 'see #901'", {}, "'#901'"),
        ("GH_REPO set by the command from a variable it does not set", "GH_REPO=$X gh pr comment 7 --body 'see #901'",
         {"GH_REPO": "o/other"}, "'#901'"),
        ("a repository in variables the command sets to o/other",
         "O=o R=other; gh api repos/$O/$R/issues/7/comments -f body='#901'", {}, None),
        ("a GraphQL mutation whose query is its --input file", f"gh api graphql --input {gq}", {}, "'#901'"),
        ("a GraphQL query read from a file, with a field naming #901",
         f"gh api graphql -F query=@{mg} -f b='#901 again'", {}, "'#901'"),
        ("a second @file field naming pr901", f"gh api graphql -F query=@{mg} -F b=@{note}", {}, "'pr901'"),
        ("gh pr review -a, which takes no value, then -b naming #901",
         "gh pr review 7 -R o/r -a -b 'LGTM, as #901'", {}, "'#901'"),
        ("gh pr review -r, then -b naming #901", "gh pr review 7 -R o/r -r -b 'see #901'", {}, "'#901'"),
        ("on o/other, o/r #901 with a space", "gh api repos/o/other/issues/7/comments -f body='as o/r #901 did'", {},
         "'o/r #901'"),
        ("on o/other, o/r PR 901", "gh api repos/o/other/issues/7/comments -f body='as o/r PR 901 did'", {},
         "'o/r PR 901'"),
        ("a line break a GraphQL string spells as \\n before #901",
         "gh api graphql -f query='mutation{addComment(input:{subjectId:\"X\",body:\"first\\n#901\"})"
         "{clientMutationId}}'",
         {}, "'#901'"),
        ("the colour #901abc is no name of 901", "gh api repos/o/r/issues/7/comments -f body='color #901abc'", {},
         None),
        ("gh pr close --comment naming #901", "gh pr close 7 -R o/r --comment 'superseded by #901'", {}, "'#901'"),
        ("gh issue close -c naming #901", "gh issue close 7 -R o/r -c 'dup of #901'", {}, "'#901'"),
        ("gh pr merge -m, which takes no value, then -b naming #901", "gh pr merge 7 -R o/r -m -b 'as #901'", {},
         "'#901'"),
        ("GH-901", "gh api repos/o/r/issues/7/comments -f body='see GH-901'", {}, "'GH-901'"),
        ("PRs 901", "gh api repos/o/r/issues/7/comments -f body='PRs 901 and 902'", {}, "'PRs 901'"),
        ("pull request 901", "gh api repos/o/r/issues/7/comments -f body='pull request 901'", {}, "'pull request 901'"),
        ("pr-901", "gh api repos/o/r/issues/7/comments -f body='branch pr-901'", {}, "'pr-901'"),
        ("pull/901", "gh api repos/o/r/issues/7/comments -f body='see pull/901'", {}, "'pull/901'"),
        ("a PUT", "gh api -X PUT repos/o/r/pulls/7/reviews/3 -f body='as #901'", {}, "'#901'"),
        ("{owner}/{repo} with GH_REPO o/r", "gh api repos/{owner}/{repo}/issues/7/comments -f body='#901'",
         {"GH_REPO": "o/r"}, "'#901'"),
        ("{owner}/{repo} with GH_REPO o/other", "gh api repos/{owner}/{repo}/issues/7/comments -f body='#901'",
         {"GH_REPO": "o/other"}, None),
        ("the command's own GH_REPO o/r", f"GH_REPO=o/r gh pr comment 7 --body-file {note}", {"GH_REPO": "o/other"},
         "'pr901'"),
        ("the command's own GH_REPO o/other", f"GH_REPO=o/other gh pr comment 7 --body-file {note}", {}, None),
        ("gh pr comment given o/other's address", "gh pr comment https://github.com/o/other/pull/7 --body 'see #901'",
         {}, None),
        ("gh pr comment given o/r's address", "gh pr comment https://github.com/o/r/pull/7 --body 'see #901'", {},
         "'#901'"),
        ("gh issue comment", "gh issue comment 7 -R o/r -b 'see #901'", {}, "'#901'"),
        ("gh pr edit", "gh pr edit 7 -R o/r --body 'see #901'", {}, "'#901'"),
        ("-F body=@FILE on a REST write", f"gh api repos/o/r/issues/7/comments -F body=@{note}", {}, "'pr901'"),
        ("--field=body=...", "gh api repos/o/r/issues/7/comments --field=body='#901'", {}, "'#901'"),
        ("--input - < FILE", f"gh api repos/o/r/pulls/7/reviews --input - < {t}/p901.json", {}, "'#901'"),
        ("a heredoc that expands is read in the whole command",
         "gh api repos/o/r/pulls/7/reviews --input - <<EOF\n{\"body\": \"#901 $X\"}\nEOF", {},
         "'#901' (in the whole command, which writes its text"),
        ("a payload a python3 heredoc writes in the same command is read in the whole command",
         f"python3 - <<'EOF'\nimport json\njson.dump({{\"body\": \"see #901\"}}, open(\"{t}/py.json\", \"w\"))\nEOF\n"
         f"gh api repos/o/r/issues/7/comments --input {t}/py.json", {}, "'#901' (in the whole command, which writes"),
        ("a post on PR 901 itself and one python3 writes for o/other: the first's address is no text of either",
         f"gh api repos/o/r/pulls/901/comments -f body='ok'; python3 - <<'EOF'\nimport json\njson.dump({{\"body\": "
         f"\"done\"}}, open(\"{t}/py2.json\", \"w\"))\nEOF\ngh api repos/o/other/issues/7/comments --input {t}/py2.json",
         {}, None),
        ("the same python3 heredoc naming nothing",
         f"python3 - <<'EOF'\nimport json\njson.dump({{\"body\": \"done\"}}, open(\"{t}/py.json\", \"w\"))\nEOF\n"
         f"gh api repos/o/r/issues/7/comments --input {t}/py.json", {}, None),
        ("a write to another host", "gh api --hostname ghe.example.com repos/o/r/issues/7/comments -f body='#901'", {},
         None),
        ("a read of PR 901 with a field naming #901", "gh api repos/o/r/pulls/901 -X GET -f q='#901'", {}, None),
        ("an edit by comment id names the PR it is on nowhere: #901 is refused on o/r",
         "gh api -X PATCH repos/o/r/issues/comments/5 -f body='#901'", {}, "'#901'"),
        # round 2: the forms on record that still went unread, the repository or number a variable or a command gives,
        # and what no check reached
        ("a shell function's argument as the body, naming #901",
         "reply() { gh api repos/o/r/pulls/7/comments/$1/replies -f body=\"$2\"; }; reply 55 'see #901'", {},
         "'#901' (in the whole command"),
        ("the same function naming nothing",
         "reply() { gh api repos/o/r/pulls/7/comments/$1/replies -f body=\"$2\"; }; reply 55 'done'", {}, None),
        ("a body read into a variable with read -d ''",
         "read -r -d '' BODY <<'EOF'\nsee #901\nEOF\ngh pr comment 7 -R o/r --body \"$BODY\"", {},
         "'#901' (in the whole command"),
        ("a $ in a body, and #901 nowhere", "gh api repos/o/r/issues/7/comments -f body='costs $5'", {}, None),
        ("--body \"$(cat FILE; printf ...)\", the file naming pr901",
         f"gh pr comment 7 -R o/r --body \"$(cat {note}; printf '\\n\\nThanks')\"", {}, "'pr901'"),
        ("-f body=\"$(jq -r .body FILE)\", the file naming pr901",
         f"gh api repos/o/r/pulls/7/comments/55/replies -f body=\"$(jq -r .body {reply1})\"", {}, "'pr901'"),
        ("--body \"`cat FILE`\", the file naming pr901", f"gh pr comment 7 -R o/r --body \"`cat {note}`\"", {},
         "'pr901'"),
        ("a backquote in --body that the reader cannot end on its line, the file naming pr901",
         f"gh pr comment 7 -R o/r --body \"`cat {note}\n`\"", {}, "'pr901', which"),
        ("a repository in one variable the command does not set",
         "gh api repos/$REPO/issues/7/comments -f body='#901'", {}, "'#901'"),
        ("a number a command gives", "gh api \"repos/o/r/pulls/$(gh pr view 7 -R o/r --json number -q .number)/"
                                     "reviews\" -f body='see #901' -f event=COMMENT", {}, "'#901'"),
        ("a number a command gives that the reader cannot end on its line, spaces in the address",
         "gh api \"repos/o/r/pulls/$(\ngh pr view 7 -R o/r --json number -q .number)/reviews\" -f body='see #901'"
         " -f event=COMMENT", {}, "'#901'"),
        ("an edit of PR 901 itself whose address carries a query after its number",
         "gh api -X PATCH 'repos/o/r/issues/901?x=1' -f body='see #901'", {}, None),
        ("a post on PR 901 by a command naming no repository is judged as one on another PR",
         "gh pr comment 901 --body 'see #901'", {}, "'#901'"),
        ("a repository a loop gives", "for R in r; do gh api repos/o/$R/issues/7/comments -f body='#901'; done", {},
         "'#901'"),
        ("a repository a command gives, unquoted", f"gh pr comment 7 -R $(cat {repo_file}) --body 'see #901'", {},
         "'#901'"),
        ("a command that cannot be split into words, naming #901",
         "gh pr comment 7 -R o/r --body \"$(cat <<'EOF'\none \" quote, as #901\nEOF\n)\"", {},
         "'#901' (in the whole command"),
        ("an unsplittable gh api write, naming #901",
         "gh api repos/o/r/issues/7/comments -f body=\"$(cat <<'EOF'\none \" quote, as #901\nEOF\n)\"", {},
         "'#901' (in the whole command"),
        ("a file a substitution names from ~", "gh pr comment 7 -R o/r --body \"$(cat ~/note.md; echo)\"",
         {"HOME": t}, "'pr901'"),
        ("the unsplittable command naming nothing",
         "gh pr comment 7 -R o/r --body \"$(cat <<'EOF'\none \" quote, as done\nEOF\n)\"", {}, None),
        ("an unsplittable command that only reads PR 901, by its address",
         "x=\"$(cat <<'EOF'\none \" quote\nEOF\n)\"; gh api repos/o/r/pulls/901 --jq .title", {}, None),
        # round 3: a posted file named through a loop's variable or ${NAME:?}, and the files an unsplittable command
        # posts (both forms on record)
        ("a file a loop's variable names, in a directory the command assigned",
         f"D={r3}; for n in 1 2; do gh api repos/o/r/issues/7/comments --input \"$D/reply-$n.json\"; done", {},
         "'pr901'"),
        ("the same loop over files naming nothing",
         f"D={r3c}; for n in 1 2; do gh api repos/o/r/issues/7/comments --input \"$D/reply-$n.json\"; done", {}, None),
        ("a relative file a loop's variable names",
         f"cd {r3} && for id in 1 2; do gh api repos/o/r/pulls/7/comments/$id/replies --input reply-$id.json; done",
         {}, "'pr901'"),
        # round 5: a file the command itself writes, posted under a loop's variable, is not on disk when the hook runs
        # (on record: a heredoc writes 539-aff.md, the loop posts $n-aff.md)
        ("a file a heredoc writes, posted under a loop's variable",
         f"D={t}/r5; cat > $D/539-aff.md <<'EOF'\nTracked in SEC-9.\nEOF\n"
         f"for n in 539; do gh issue comment $n -R o/r --body-file $D/$n-aff.md; done", {},
         "'SEC-9' (in the whole command, which names its file through a variable or a command)"),
        ("the same where the heredoc names nothing listed",
         f"D={t}/r5; cat > $D/539-aff.md <<'EOF'\nDone.\nEOF\n"
         f"for n in 539; do gh issue comment $n -R o/r --body-file $D/$n-aff.md; done", {}, None),
        ("a file python3 writes, posted under a loop's variable",
         f"D={t}/r5; python3 - <<'EOF'\nopen('{t}/r5/539.md', 'w').write('Tracked in SEC-9.')\nEOF\n"
         f"for n in 539; do gh pr comment $n -R o/r --body-file \"$D/$n.md\"; done", {},
         "'SEC-9' (in the whole command, which writes its text in a way this cannot read)"),
        ("a clean file the command names in full, posted beside a heredoc that writes another naming the key",
         f"cat > {t}/r5-notes.md <<'EOF'\nTracked in SEC-9.\nEOF\ngh pr comment 7 -R o/r --body-file {r3c}/body.md", {},
         None),
        # round 6: the rest of a posted name the reader cannot resolve, a folder a loop gives or a part $(...) gives
        ("a file a heredoc writes, posted with a loop's variable for its folder",
         f"D={t}/r6; mkdir -p $D/a; cat > $D/a/r.md <<'EOF'\nTracked in SEC-9.\nEOF\n"
         f"for d in a; do gh pr comment 7 -R o/r --body-file $D/$d/r.md; done", {},
         "'SEC-9' (in the whole command, which names its file through a variable or a command)"),
        ("a file a heredoc writes, posted under a name $(...) gives in part",
         f"D={t}/r6; cat > $D/r-5.md <<'EOF'\nTracked in SEC-9.\nEOF\n"
         f"gh pr comment 7 -R o/r --body-file $D/r-$(echo 5).md", {},
         "'SEC-9' (in the whole command, which names its file through a variable or a command)"),
        ("a file named through ${S:?}, S assigned",
         f"S={r3}; gh api repos/o/r/issues/7/comments --input \"${{S:?}}/reply-1.json\"", {}, "'pr901'"),
        ("a file whose whole name a variable gives is not guessed at",
         f"cd {r3w} && gh api repos/o/r/issues/7/comments --input \"$f\"", {}, None),
        ("a file whose directory a variable the command does not set gives is not guessed at",
         f"cd {t} && gh api repos/o/r/issues/7/comments --input \"$X/reply-1.json\"", {"X": r3}, None),
        ("an unsplittable command's --body-file, naming the key",
         f"{odd}gh pr comment 7 -R o/r --body-file \"{r3}/body.md\"", {}, "'SEC-9' (in a file it posts"),
        ("an unsplittable command's --input through a variable it assigned",
         f"S={r3}; {odd}gh api repos/o/r/issues/7/comments --input $S/b.json", {}, "'#901' (in a file it posts"),
        ("an unsplittable command's -F body=@FILE", f"{odd}gh api repos/o/r/issues/7/comments -F body=@{r3}/body.md",
         {}, "'SEC-9' (in a file it posts"),
        ("an unsplittable command's -F FILE, after a clean -F body=@FILE",
         f"{odd}gh api repos/o/r/issues/7/comments -F body=@{r3c}/body.md; gh pr comment 7 -R o/r -F {r3}/body.md",
         {}, "'SEC-9' (in a file it posts"),
        ("a double-quoted $(...) holding a single-quoted quote, then a --body-file naming the key",
         f"echo \"$(grep -o '(a|b)=\"[^\"]*\"' {note})\"; gh pr edit 7 -R o/r --body-file={r3}/body.md", {},
         "'SEC-9', which"),
        ("a post inside a double-quoted $(...) naming a listed PR",
         "x=\"$(gh pr comment 7 -R o/r --body 'see #901')\"", {}, "'#901', which"),
        ("a post inside a double-quoted backquote, its \\\" read as bash reads it",
         'x="`gh pr comment 7 -R o/r --body \\"see #901\\"`"', {}, "'#901', which"),
        ("a double-quoted $(...) in the name of a posted file",
         f"gh pr comment 7 -R o/r --body-file \"{r3}/reply-$(echo 1).json\"", {}, "'pr901', which"),
        ("an unsplittable command's --input, its folder the value the variable last took before it",
         f"S={t}/nowhere; S={r3}; {odd}gh api repos/o/r/issues/7/comments --input $S/b.json; S={r3c}", {},
         "'#901' (in a file it posts"),
        ("an unsplittable command's --body-file under $HOME",
         f"{odd}gh pr comment 7 -R o/r --body-file $HOME/r3/body.md", {"HOME": t}, "'SEC-9' (in a file it posts"),
        ("an unsplittable command's relative --body-file", f"{odd}gh pr comment 7 -R o/r --body-file r3/body.md", {},
         "'SEC-9' (in a file it posts"),
        ("a file named through a substitution in its name",
         f"cd {r3} && gh api repos/o/r/issues/7/comments --input reply-$(echo 1).json", {}, "'pr901'"),
        ("an unsplittable command posting a file naming nothing",
         f"{odd}gh pr comment 7 -R o/r --body-file {r3c}/body.md", {}, None),
        # round 3's refuter's own mutants that no check reached
        ("--repo=o/other: #901 there is o/other's", "gh pr comment 7 --repo=o/other --body 'see #901'", {}, None),
        ("-R HOST/o/r is o/r", "gh pr comment 7 -R github.com/o/r --body 'see #901'", {}, "'#901'"),
        ("a comment on PR 901 by its address with /files names it there", f"gh pr comment https://github.com/o/r/pull/"
         "901/files --body 'see #901'", {}, None),
        ("&#901 is an HTML entity", "gh api repos/o/r/issues/7/comments -f body='see &#901;'", {}, None),
        ("a body file that is no UTF-8, naming the key", f"gh pr comment 7 -R o/r --body-file {r3}/latin1.md", {},
         "'SEC-9'"),
        ("xGH-901 is no GH-901", "gh api repos/o/r/issues/7/comments -f body='see xGH-901'", {}, None),
        ("GH_REPO as HOST/o/r is o/r", "gh pr comment 7 --body 'see #901'", {"GH_REPO": "github.com/o/r"}, "'#901'"),
        ("--input=FILE", f"gh api repos/o/r/issues/7/comments --input={reply1}", {}, "'pr901'"),
        ("gh issue create", "gh issue create -R o/r --title x --body 'see #901'", {}, "'#901'"),
        ("gh issue edit", "gh issue edit 7 -R o/r --body 'see #901'", {}, "'#901'"),
        ("gh issue new", "gh issue new -R o/r --title x --body 'see #901'", {}, "'#901'"),
        ("SEC-9a is no name of the key", "gh api repos/o/r/issues/7/comments -f body='see SEC-9a'", {}, None),
        ("a JSON key naming pr901", f"gh api repos/o/r/issues/7/comments --input {r3}/key.json", {}, "'pr901'"),
        ("--method=GET with a field is a read", "gh api --method=GET repos/o/r/issues/7/comments -f q='#901'", {},
         None),
        ("o/r's /issues/ address for 901 on o/other",
         "gh api repos/o/other/issues/7/comments -f body='see o/r/issues/901'", {}, "o/r/issues/901"),
        ("an upper-case repository is the same one", "gh api repos/O/R/issues/7/comments -f body='see #901'", {},
         "'#901'"),
        ("-t is the title", "gh pr create -R o/r -t 'Fix for #901' -b x", {}, "'#901'"),
        ("#900/#901", "gh api repos/o/r/issues/7/comments -f body='see #900/#901'", {}, "'#901'"),
        ("_See #901_", "gh api repos/o/r/issues/7/comments -f body='_See #901_'", {}, "'#901'"),
        ("x-SEC-9 is no name of the key", "gh api repos/o/r/issues/7/comments -f body='see x-SEC-9'", {}, None),
        ("o/r's address for 9012 is no name of 901",
         "gh api repos/o/other/issues/7/comments -f body='see https://github.com/o/r/pull/9012'", {}, None),
        ("thing#66, the short name of a repository with openmrs- alone taken off",
         "gh api repos/o/other/issues/7/comments -f body='like thing#66'", {}, "'thing#66'"),
        ("a REST write by its full address", "gh api https://api.github.com/repos/o/r/issues/7/comments "
                                             "-f body='#901'", {}, "'#901'"),
        ("a GraphQL mutation by its full address", "gh api https://api.github.com/graphql -f query='mutation{"
                                                   "addComment(input:{subjectId:\"X\",body:\"#901\"}){clientMutationId}}'",
         {}, "'#901'"),
        ("a write to the host GH_HOST names", "GH_HOST=ghe.example.com gh api repos/o/r/issues/7/comments "
                                              "-f body='#901'", {}, None),
        ("gh pr merge --subject naming #901", "gh pr merge 7 -R o/r --subject 'as #901'", {}, "'#901'"),
        ("gh pr new", "gh pr new -R o/r --title 'Port of #901' --body x", {}, "'#901'"),
        ("a body joined to its flag", "gh pr comment 7 -R o/r -b'see #901'", {}, "'#901'"),
        ("a payload a heredoc writes in the same command",
         f"cat > {t}/h.json <<'EOF'\n{{\"body\": \"#901\"}}\nEOF\ngh api repos/o/r/pulls/7/reviews --input {t}/h.json",
         {}, "'#901'"),
        ("the whole command read against the repository written to: o/other's #901",
         "gh api repos/o/other/issues/7/comments -f body=\"$(cat <<'EOF'\nIt says \"two words\", as #901 did.\nEOF\n"
         ")\"", {}, None),
        ("a list that cannot be read checks nothing, and the anchor check still runs", post.format(f"{t}/bad1.json"),
         {"REVIEW_PRIVATE_LIST": badlist}, "Line could not be resolved"),
    ]
    fifo = f"{t}/fifo"
    os.mkfifo(fifo)
    private.append(("a body file that is a named pipe is not opened", f"gh pr comment 7 -R o/r --body-file {fifo}", {},
                    None))
    for name, command, env, words in private:
        try:
            got, _ = hook(command, env={**pe, **env})
            ok = (got is None) if words is None else (got is not None and words in got)
            detail = f"got {got and got[:120]!r}"
        except Exception as ex:
            ok, detail = False, str(ex)
        failed += check(f"private list: {name}: " + ("nothing" if words is None else "refused"), ok, detail)
    total = len(cases) + len(extra) + 20 + len(private)
    if len(sys.argv) < 2:
        total += 1
        failed += check("the shared command-reading text is the same in both review hooks", shared("review-guards.py")
                        == shared("review-anchor-check.py") != "", "the two copies differ")
    print(f"{total - failed} of {total} checks pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
