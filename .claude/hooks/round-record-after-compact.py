#!/usr/bin/env python3
"""SessionStart hook, registered with matcher `compact`: after a compaction, put back into the session the last entry of
the pr-review round record it appended to, so it resumes from the record instead of rebuilding its state. pr-review
appends to `~/.claude/pr-review-rounds/<owner>__<repo>__<n>.md` with `cat >> <file> <<'EOF'` under a `# <date> <head
sha>` header, and a mid-round entry names the scratchpad, any rig's ports and data directory, and what each running
agent checks. Added 2026-12-22, from that day's mining of 74 pr-review sessions, which held 106 compactions; of the
504 compactions in this machine's 942 pr-review sessions on record, 231 came after the session had appended to a
record (2026-12-23).

It reads the session's transcript for Bash commands that append (`>>`) to a file under pr-review-rounds/, named after
the `>>`, on the next line too after a backslash ending its line (hooks round 6), or held by the variable named there,
which the command assigns; an append a heredoc's body or a comment only quotes is none. A command is read by its text,
not run: an append written in a quoted string (`echo "cat >> .../b.md"`), or in a heredoc inside a quoted $(...), counts
as one; a variable is taken at the last value the command gives it, one after the append too; and a heredoc's operator
is read as review-guards.py reads one: a `<<` before a word opening with a letter, _, a quote or a backslash opens a
heredoc, in arithmetic too, so the lines after it, to one that is that word, are read as its body, while one before any
other word, a digit say, opens none, so an append the lines after `cat <<1` quote counts (hooks round 5). A record
appended to another way, with `tee -a`, by a path relative to a cd or with a quote inside it rather than around it
(`>> "$HOME"/.claude/…`: hooks round 6), through a variable holding only its folder, with a variable inside its name
(`>> ~/.claude/pr-review-rounds/o__r__$N.md`, whether the command assigns it or not: no append on record outside the
blind runs did so, 2026-12-23), or inside a heredoc fed to a shell, is not seen. The record appended to last is the
one printed: its last entry, from its last line opening `# ` and a date, with the other records the session appended to
named after it. An entry over 8,000 characters is printed as its first 2,000 and its last part, from the first line
opening `# ` or `## ` and a date in its last 6,000 (a round's later chunks are appended under `## `), so its header and
newest lines both stay. It says nothing when the session appended to none, or when anything cannot be read.
Tests: round-record-after-compact-test.py beside this file.
"""
import json
import os
import re
import sys

LIMIT, HEAD = 8000, 2000
RECORD = r"((?:~|\$HOME|\$\{HOME\}|/)[^\s\"';&|=]*/\.claude/pr-review-rounds/[\w.\-]+\.md)"
TARGET = re.compile(r">>(?:\s|\\\n)*[\"']?(?:" + RECORD + r"|\$\{?([A-Za-z_]\w*)\}?)")
HEADER = re.compile(r"^# \d{4}-\d{2}-\d{2}", re.M)
# a heredoc's operator, its word opening as review-guards.py's HEREDOC has it: `$((1<<2))` shifts (hooks round 5)
DOC = re.compile(r"<<(-?)[ \t]*((?=['\"\\A-Za-z_])(?:'[^'\n]*'|\"[^\"\n]*\"|\\[^\n]|[^\s;&|()<>'\"\\])+)")
CHUNK = re.compile(r"^#{1,2} \d{4}-\d{2}-\d{2}", re.M)


def commands(command):
    """The command without the text it only writes or notes: its heredocs' bodies and its comments, where an append is
    quoted, not made."""
    out, pending, quote, i, n, start = [], [], None, 0, len(command), True
    while i < n:
        ch = command[i]
        if quote:
            step = 2 if ch == "\\" and quote == '"' else 1
            quote = None if ch == quote else quote
            out.append(command[i:i + step])
            i += step
            continue
        if ch == "\\" or command.startswith("<<<", i):
            step = 2 if ch == "\\" else 3
            out.append(command[i:i + step])
            i, start = i + step, False
            continue
        m = DOC.match(command, i) if command.startswith("<<", i) else None
        if ch == "#" and start:  # a comment, to the end of its line
            j = command.find("\n", i)
            i = n if j < 0 else j
            continue
        if m:
            pending.append((m.group(1) == "-", re.sub(r"['\"\\]", "", m.group(2))))
            out.append(m.group(0))
            i, start = m.end(), False
            continue
        quote = ch if ch in "'\"" else None
        out.append(ch)
        i, start = i + 1, ch in " \t\n;&|()"
        if ch == "\n":
            for strip, delim in pending:  # the body, to the line that is its delimiter
                while i < n:
                    j = command.find("\n", i)
                    line, i = (command[i:], n) if j < 0 else (command[i:j], j + 1)
                    if (line.lstrip("\t") if strip else line) == delim:
                        break
            pending = []
    return "".join(out)


def appended(transcript):
    """The round records the session appended to, in the order of their last append."""
    order = []
    with open(transcript, errors="replace") as f:
        for line in f:
            if "pr-review-rounds" not in line or '"tool_use"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") != "assistant":
                continue
            for x in (d.get("message") or {}).get("content") or []:
                if not (isinstance(x, dict) and x.get("type") == "tool_use" and x.get("name") == "Bash"):
                    continue
                command = commands((x.get("input") or {}).get("command") or "")
                for record, name in TARGET.findall(command):
                    if name:
                        held = re.findall(r"(?:^|[\s;&|(])" + name + r"=[\"']?" + RECORD, command)
                        record = held[-1] if held else None
                    if not record:
                        continue
                    path = re.sub(r"^(~|\$HOME|\$\{HOME\})", os.path.expanduser("~"), record)
                    if path in order:
                        order.remove(path)
                    order.append(path)
    return order


def last_entry(text):
    """(a record's last entry as printed, how many entries it has), or (None, 0) when it has none."""
    starts = [m.start() for m in HEADER.finditer(text)]
    if not starts:
        return None, 0
    entry = text[starts[-1]:].rstrip("\n")
    if len(entry) > LIMIT:
        late = len(entry) - (LIMIT - HEAD)
        chunk = CHUNK.search(entry, late)
        start = chunk.start() if chunk else entry.find("\n", late) + 1 or late
        end = entry.rfind("\n", 0, HEAD) if "\n" in entry[:HEAD] else HEAD
        out = entry[end:start]  # the line breaks at its ends stay, around the note
        left = len(out) - out.startswith("\n") - out.endswith("\n")
        entry = entry[:end] + f"\n[{left:,} characters left out here; the file holds them]\n" + entry[start:]
    return entry, len(starts)


def context(transcript):
    records = [p for p in appended(transcript) if os.path.isfile(p)]
    if not records:
        return None
    path = records[-1]
    with open(path, errors="replace") as f:
        entry, count = last_entry(f.read())
    if entry is None:
        return None
    held = "its only entry" if count == 1 else f"one of {count}: read the file for the earlier ones"
    head = (f"Before this compaction, the session appended to the pr-review round record {path}. Its last entry "
            f"follows ({held}).")
    if records[:-1]:
        head += " The session also appended to: " + ", ".join(records[:-1]) + "."
    return head + "\n\n" + entry


def main():
    try:
        data = json.load(sys.stdin)
        if data.get("source", "compact") != "compact":
            return 0
        text = context(data["transcript_path"])
    except Exception:  # a SessionStart hook that fails must not stop the session
        return 0
    if text:
        json.dump({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
