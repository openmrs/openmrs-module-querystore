"""For each case-221 run: its searches for appointment voiding, and whether any search's output named either voiding
class. usage: voided_greps.py <date> <run>...   (--calibrate <stream>... reads streams by path instead of run names)"""
import json, os, sys
V = ("SingleAppointmentRecurringPatternUpdateService", "AbstractRecurringAppointmentsService")
date = sys.argv[1]
for run in sys.argv[2:]:
    f = run if date == "--calibrate" else os.path.expanduser(f"~/.claude/blind-runs/{date}-{run}/log/out.jsonl")
    uses, rows = {}, []
    for line in open(f, errors="replace"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        m = d.get("message") if isinstance(d, dict) else None
        c = m.get("content") if isinstance(m, dict) else None
        if not isinstance(c, list):
            continue
        for b in c:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                s = json.dumps(b.get("input", {}))
                if "setVoided" in s or ("void" in s.lower() and "grep" in s):
                    uses[b["id"]] = s
            elif b.get("type") == "tool_result" and b.get("tool_use_id") in uses:
                out = json.dumps(b.get("content"))
                cmd = uses[b["tool_use_id"]]
                rows.append((any(v in out for v in V), cmd[:110]))
    shown = any(r[0] for r in rows)
    print(f"{run}: voiding searches {len(rows)}, any output naming a voider: {shown}")
    for named, cmd in rows[:4]:
        print(f"    named={named} {cmd}")
