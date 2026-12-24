#!/usr/bin/env python3
"""Tests for round-record-after-compact.py. Each case writes a transcript and round records under a scratch HOME, feeds
the hook what Claude Code sends a SessionStart hook (JSON on stdin) and reads what it adds to the session. Run
`python3 round-record-after-compact-test.py [HOOK]`; HOOK defaults to the file beside this one. Exit 0 when every
case passes, 1 otherwise."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "round-record-after-compact.py")


def bash(command):
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "t", "name": "Bash", "input": {"command": command}}]}}


def main():
    home = tempfile.mkdtemp(prefix="round-record-test-")
    rounds = f"{home}/.claude/pr-review-rounds"
    os.makedirs(rounds)
    a, b = f"{rounds}/o__r__1.md", f"{rounds}/o__r__2.md"
    with open(a, "w") as f:
        f.write("# 2026-12-20 aaa (round 1)\nposted x\n\n# 2026-12-21 bbb (round 2, mid-round)\nscratchpad /s/1\n"
                "# not a header: a shell comment\nrig on 18123\n")
    with open(b, "w") as f:
        f.write("# 2026-12-21 ccc (round 1)\nonly entry of b\n")
    long = f"{rounds}/o__r__3.md"
    with open(long, "w") as f:
        f.write("# 2026-12-21 ddd\n" + "x" * 9000 + "\nTAIL\n")
    bare = f"{rounds}/o__r__4.md"
    with open(bare, "w") as f:
        f.write("no headers here\n")
    edge = f"{rounds}/o__r__6.md"  # an entry of exactly 8,000 characters, and one of 8,001
    with open(edge, "w") as f:
        f.write("# 2026-12-22 ggg\n" + "e" * (8000 - 17 - 4) + "\nEND\n")
    undecoded = f"{rounds}/o__r__8.md"  # a byte that is no UTF-8
    with open(undecoded, "wb") as f:
        f.write(b"# 2026-12-22 iii\nbefore \xff after\n")
    over = f"{rounds}/o__r__7.md"
    with open(over, "w") as f:
        f.write("# 2026-12-22 hhh\n" + "e" * (8001 - 17 - 4) + "\nEND\n")
    chunks = f"{rounds}/o__r__5.md"  # a round whose later chunks were appended under ## headers
    with open(chunks, "w") as f:
        f.write("# 2026-12-20 eee (round 1)\nold round\n# 2026-12-22 fff (round 2)\nscratchpad /s/2\n"
                + "".join(f"early line {k:03} " + "y" * 80 + "\n" for k in range(60))
                + "## 2026-12-22 own findings\n" + "".join(f"found {k:03} " + "w" * 80 + "\n" for k in range(25))
                + "## 2026-12-22 mid-round\n" + "".join(f"late line {k:03} " + "z" * 80 + "\n" for k in range(40))
                + "## 2026-12-22 round end\nNEWEST\n")

    def transcript(name, *entries):
        p = f"{home}/{name}.jsonl"
        with open(p, "w") as f:
            for e in entries:
                f.write((e if isinstance(e, str) else json.dumps(e)) + "\n")
        return p

    def hook(path, source="compact", raw=None):
        data = raw if raw is not None else json.dumps({"session_id": "t", "transcript_path": path,
                                                       "hook_event_name": "SessionStart", "source": source})
        p = subprocess.run([sys.executable, HOOK], input=data, capture_output=True, text=True,
                           env=dict(os.environ, HOME=home), timeout=60)
        if p.returncode != 0 or p.stderr:
            raise RuntimeError(f"exit {p.returncode}: {p.stderr.strip()}")
        if not p.stdout.strip():
            return None
        out = json.loads(p.stdout)["hookSpecificOutput"]
        if out["hookEventName"] != "SessionStart":
            raise RuntimeError(f"unexpected answer {out}")
        return out["additionalContext"]

    append_a = bash("mkdir -p ~/.claude/pr-review-rounds && cat >> ~/.claude/pr-review-rounds/o__r__1.md <<'EOF'"
                    "\n# x\nEOF")
    append_b = bash(f"cat >> {b} <<'EOF'\n# 2026-12-21 ccc\nEOF")
    cases = [
        # (name, transcript, source, the text that must appear (None: nothing), text that must not)
        ("no append", transcript("t0", bash("ls ~/.claude/pr-review-rounds/o__r__1.md")), "compact", None, None),
        ("an append: the last entry, its count, the path", transcript("t1", append_a), "compact",
         ["o__r__1.md. Its last entry follows (one of 2", "# 2026-12-21 bbb (round 2, mid-round)", "rig on 18123"],
         "posted x"),
        ("a record with one entry", transcript("t2", append_b), "compact", ["(its only entry)", "only entry of b"],
         None),
        ("the record appended to last, the other named", transcript("t3", append_a, append_b), "compact",
         ["only entry of b", f"The session also appended to: {a}."], "rig on 18123"),
        ("an earlier record appended to again comes last", transcript("t4", append_a, append_b, append_a), "compact",
         ["rig on 18123", f"The session also appended to: {b}."], "only entry of b"),
        ("an append through a variable", transcript(
            "t5", bash("R=$HOME/.claude/pr-review-rounds/o__r__2.md; cat >> \"$R\" <<'EOF'\n# y\nEOF")), "compact",
         ["only entry of b"], None),
        ("reading a record is not appending", transcript("t6", bash(f"cat {a}; echo x >> /tmp/log")), "compact", None,
         None),
        ("a record that is gone", transcript("t7", bash("cat >> ~/.claude/pr-review-rounds/o__r__9.md <<'EOF'\nEOF")),
         "compact", None, None),
        ("a record with no dated header", transcript("t8", bash(f"cat >> {bare} <<'EOF'\nEOF")), "compact", None,
         None),
        ("a long entry keeps its header and its newest line", transcript("t9", bash(f"cat >> {long} <<'EOF'\nEOF")),
         "compact", ["Its last entry follows (its only entry).\n\n# 2026-12-21 ddd\n[9,000 characters left out here; "
                     "the file holds them]\nTAIL"], "xx"),
        ("a long round keeps its header and its chunks from the first ## in its last 6,000", transcript(
            "t14", bash(f"cat >> {chunks} <<'EOF'\nEOF")), "compact",
         ["(one of 2: read the file", "\n\n# 2026-12-22 fff (round 2)\nscratchpad /s/2\nearly line 000",
          "characters left out here; the file holds them]\n## 2026-12-22 mid-round\nlate line 000",
          "late line 039", "## 2026-12-22 round end\nNEWEST"], "found 024"),
        ("an entry of 8,000 characters is printed whole", transcript("t16", bash(f"cat >> {edge} <<'EOF'\nEOF")),
         "compact", ["# 2026-12-22 ggg\neee", "e\nEND"], "characters left out"),
        ("an entry of 8,001 characters is shortened", transcript("t17", bash(f"cat >> {over} <<'EOF'\nEOF")),
         "compact", ["# 2026-12-22 hhh\n[7,980 characters left out here; the file holds them]\nEND"], None),
        ("the variable's last value names the record", transcript("t18", bash(
            f"R={a}; R={b}; cat >> \"$R\" <<'EOF'\n# z\nEOF")), "compact", ["only entry of b"], None),
        ("an append through ${VAR}", transcript("t19", bash(f"R={b}; cat >> \"${{R}}\" <<'EOF'\n# z\nEOF")),
         "compact", ["only entry of b"], None),
        ("a tool call in an entry that is not the assistant's", transcript("t20", {
            "type": "summary", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": "s", "name": "Bash", "input": {
                    "command": f"cat >> {b} <<'EOF'\nx\nEOF"}}]}}), "compact", None, None),
        ("a command another tool runs is not a Bash append", transcript("t15", {
            "type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": "m", "name": "Monitor", "input": {
                    "command": f"cat >> {b} <<'EOF'\nx\nEOF"}}]}}), "compact", None, None),
        ("a start that is not a compaction", transcript("t10", append_a), "startup", None, None),
        ("a later append to a record that is gone", transcript(
            "t13", append_a, bash("cat >> ~/.claude/pr-review-rounds/o__r__9.md <<'EOF'\nEOF")), "compact",
         ["rig on 18123"], None),
        ("a line that is not JSON is skipped", transcript("t11", '{"tool_use" pr-review-rounds, not json', append_b),
         "compact",
         ["only entry of b"], None),
        # a record named with ${HOME} (hooks round 4: no check covered it)
        ("an append to a record named with ${HOME}", transcript("t21", bash(
            "cat >> ${HOME}/.claude/pr-review-rounds/o__r__2.md <<'EOF'\n# y\nEOF")), "compact", ["only entry of b"],
         None),
        # a heredoc's body is text the command writes, so an append it quotes is none (hooks round 4)
        ("an append a later heredoc's body only quotes", transcript("t22", append_a, bash(
            f"cat > {home}/brief.md <<'EOF'\nthen append: cat >> {b} <<'X'\nEOF")), "compact", ["rig on 18123"],
         "only entry of b"),
        ("an append after a heredoc whose body quotes another", transcript("t23", bash(
            f"cat > {home}/n.md <<'EOF'\ncat >> {a}\nEOF\ncat >> {b} <<'EOF'\n# z\nEOF")), "compact",
         ["only entry of b"], f"also appended to: {a}"),
        ("a <<- body ends at its delimiter after tabs", transcript("t24", bash(
            f"cat > {home}/n.md <<-EOF\n\tcat >> {a}\n\tEOF\ncat >> {b} <<'EOF'\n# z\nEOF")), "compact",
         ["only entry of b"], f"also appended to: {a}"),
        ("a << inside quotes opens no heredoc", transcript("t25", append_a, bash(
            f"echo 'a <<END b'\ncat >> {b} <<'EOF'\n# z\nEOF")), "compact", ["only entry of b"], None),
        ("a here-string opens no heredoc", transcript("t26", append_a, bash(
            f"cat <<< x\ncat >> {b} <<'EOF'\n# z\nEOF")), "compact", ["only entry of b"], None),
        ("an append a comment only quotes", transcript("t27", append_a, bash(f"echo done # then: cat >> {b}")),
         "compact", ["rig on 18123"], "only entry of b"),
        ("an escaped quote inside double quotes ends no quote", transcript("t29", append_a, bash(
            f'echo "a \\" <<END b"\ncat >> {b} <<\'EOF\'\n# z\nEOF')), "compact", ["only entry of b"], None),
        ("a heredoc after a string that ends in an escaped quote", transcript("t37", append_a, bash(
            f'echo "a\\"" <<END\ncat >> {b}\nEND')), "compact", ["rig on 18123"], "only entry of b"),
        ("an escaped < opens no heredoc", transcript("t30", append_a, bash(
            f"echo \\<<END\ncat >> {b} <<'EOF'\n# z\nEOF")), "compact", ["only entry of b"], None),
        ("a # inside a word starts no comment", transcript("t28", append_a, bash(f"echo a#b; cat >> {b} <<'EOF'\n# z"
                                                                                  "\nEOF")), "compact",
         ["only entry of b"], None),
        ("an append a comment line only quotes", transcript("t31", append_a, bash(f"echo done\n# then: cat >> {b}")),
         "compact", ["rig on 18123"], "only entry of b"),
        ("an append on the line after a comment", transcript("t36", append_a, bash(
            f"echo hi # note\ncat >> {b} <<'EOF'\n# z\nEOF")), "compact", ["only entry of b"], None),
        ("an append two lines after a heredoc's body", transcript("t32", append_a, bash(
            f"cat > {home}/n.md <<'EOF'\nx\nEOF\necho hi\ncat >> {b} <<'EOF'\n# z\nEOF")), "compact",
         ["only entry of b"], None),
        ("a heredoc whose delimiter follows a blank", transcript("t33", append_a, bash(
            f"cat > {home}/brief.md << 'EOF'\nthen: cat >> {b}\nEOF")), "compact", ["rig on 18123"], "only entry of b"),
        ("a heredoc whose delimiter is double-quoted", transcript("t34", append_a, bash(
            f'cat > {home}/brief.md <<"EOF"\nthen: cat >> {b}\nEOF')), "compact", ["rig on 18123"], "only entry of b"),
        ("a heredoc whose delimiter is escaped", transcript("t35", append_a, bash(
            f"cat > {home}/brief.md <<\\EOF\nthen: cat >> {b}\nEOF")), "compact", ["rig on 18123"], "only entry of b"),
        # a bit shift is no heredoc: a heredoc's word opens with a letter, _, a quote or a backslash, as
        # review-guards.py reads one (hooks round 5)
        ("an append after a bit shift is read", transcript("t38", append_a, bash(
            f"n=$((1<<2))\ncat >> {b} <<'EOF'\n# z\nEOF")), "compact", ["only entry of b"], None),
        # rules the docstring states that no check covered (hooks round 5)
        ("a comment right after ( quotes no append", transcript("t39", append_a, bash(
            f"(# then: cat >> {b}\necho hi)")), "compact", ["rig on 18123"], "only entry of b"),
        ("a record holding a byte that is no UTF-8 is read", transcript("t40", bash(
            f"cat >> {undecoded} <<'EOF'\nEOF")), "compact", ["# 2026-12-22 iii\nbefore \ufffd after"], None),
        # an append whose path follows a line continuation (hooks round 6: the refuter's shape)
        ("an append whose path follows a line continuation", transcript("t41", append_a, bash(
            f"cat >> \\\n    {b} <<'EOF'\n# z\nEOF")), "compact", ["only entry of b"], None),
        # a rule the docstring states that no check covered: the refuter's own mutant survived it (hooks round 6)
        ("a heredoc's word opening with _ opens one", transcript("t42", append_a, bash(
            f"cat > {home}/n.md <<_EOF\nthen: cat >> {b}\n_EOF")), "compact", ["rig on 18123"], "only entry of b"),
        # every command in the transcript is read, not only those before the first it skips (hooks round 12)
        ("a line naming no record, then an append", transcript("t43", bash("ls"), append_b), "compact",
         ["only entry of b"], None),
        ("an entry that is not the assistant's, then an append", transcript("t44", {
            "type": "progress", "data": {"message": {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "p", "name": "Bash", "input": {
                    "command": f"cat >> {a} <<'EOF'\nx\nEOF"}}]}}}}, append_b), "compact", ["only entry of b"],
         f"also appended to: {a}"),
        ("a text before the append in one message", transcript("t45", {
            "type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "text", "text": "appending to pr-review-rounds"},
                {"type": "tool_use", "id": "u", "name": "Bash", "input": {
                    "command": f"cat >> {b} <<'EOF'\n# z\nEOF"}}]}}), "compact", ["only entry of b"], None),
        ("an append to another file, then one to a record", transcript("t46", bash(
            f"echo x >> $LOG; cat >> {b} <<'EOF'\n# z\nEOF")), "compact", ["only entry of b"], None),
    ]
    failed = 0
    for name, path, source, want, unwanted in cases:
        try:
            got = hook(path, source)
            # what must not appear is read with the test's own folder taken out of both: the hook prints the
            # record's path, and mkdtemp's random name may hold it ("xx" in about 1 run in 200; 2026-12-23), while a
            # record's path in it holds the folder too (hooks round 5: taken out of the output alone, such a text
            # could never be found)
            ok = got is None if want is None else (got is not None and all(w in got for w in want) and (
                unwanted is None or unwanted.replace(home, "") not in got.replace(home, "")))
            detail = f"got {'nothing' if got is None else repr(got[:200])}"
        except Exception as ex:  # a crash fails the case
            ok, detail = False, f"crashed: {ex}"
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {detail}"))
    extra = [("no source given: read as a compaction", lambda: hook(None, raw=json.dumps(
                {"transcript_path": transcript("t12", append_b)})) is not None),
             ("a transcript that is gone", lambda: hook(f"{home}/missing.jsonl") is None),
             ("stdin that is not JSON", lambda: hook(None, raw="not json") is None)]
    for name, run in extra:
        try:
            ok = run()
        except Exception as ex:
            ok = False
            print(f"     {ex}")
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}")
    total = len(cases) + len(extra)
    print(f"{total - failed} of {total} checks pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
