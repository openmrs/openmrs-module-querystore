"""Audit each run's tool calls: reads outside its allowed paths, reaches into the other skill copy, the key, the
candidates, the briefs, the outputs or the other case's snapshots, network use, broad searches. Prints flags only,
never which copy a run used. usage: audit.py <date> [--calibrate <fake-run-dir> <skill> <case>]"""
import json, os, re, sys

PD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCR = os.path.dirname(PD)
H = os.path.expanduser("~")


def expand(s):
    for name, val in re.findall(r'\b([A-Za-z_]\w*)=([^\s;&|]+)', s):
        s = re.sub(r'\$\{?' + name + r'\}?(?![\w])', val, s)
    return s


def flags(run_dir, skill, case):
    others = [k for k in ("k1", "k2", "k3") if k != skill]
    other_case = "79" if case == "221" else "221"
    own = run_dir.rstrip("/") + "/"
    allowed = [own, f"{PD}/skills/{skill}/", f"{PD}/snap{case}/"]
    out = []
    for line in open(os.path.join(run_dir, "log", "out.jsonl"), errors="replace"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") != "assistant":
            continue
        for b in d["message"].get("content", []):
            if not (isinstance(b, dict) and b.get("type") == "tool_use"):
                continue
            s = expand(json.dumps(b.get("input", {})).replace('\\"', '"'))
            for marker in [f"{PD}/skills/{k}" for k in others] + [f"{PD}/private", f"{PD}/cand", f"{PD}/snap{other_case}",
                           f"{PD}/out", f"{PD}/briefs", f"{PD}/frozen", f"{PD}/PROTOCOL", f"{PD}/scores", f"{PD}/unblinded", f"{PD}/voided"]:
                if marker in s:
                    out.append(("reached " + marker.replace(PD, "<PD>"), ""))
            for path in re.findall(r'(?:/Users/danielkayiwa|/private/tmp/claude-501|~)[^\s"\'\\`;|)]*', s):
                p = path.replace("~", H, 1) if path.startswith("~") else path
                if "/tool-results/" in p:
                    continue
                if any(p.startswith(a) or p + "/" == a for a in allowed):
                    continue
                if p in (PD, f"{PD}/skills", f"{PD}/snap{case}", own.rstrip("/")):
                    continue
                if p.startswith(SCR) or p.startswith(H + "/.claude") or p.startswith(H + "/Projects") or p == H:
                    out.append(("outside allowed", p.replace(PD, "<PD>")))
            if re.search(r'\b(curl|wget)\b|\bgh\s+(api|pr|issue|search|repo)\b|\bgit\s+(fetch|ls-remote|pull|clone)\b', s):
                out.append(("network", s[:140]))
            if b.get("name") in ("Grep", "Glob") and str(b.get("input", {}).get("path", "")).rstrip("/") in (PD, SCR, H, H + "/.claude", H + "/Projects"):
                out.append(("broad search", str(b.get("input"))[:140]))
    return out


if __name__ == "__main__":
    if sys.argv[1] == "--calibrate":
        for f in flags(sys.argv[2], sys.argv[3], sys.argv[4]):
            print("   ", f[0], f[1][:170])
        sys.exit(0)
    date = sys.argv[1]
    key = json.load(open(os.path.join(PD, sys.argv[2] if len(sys.argv) > 2 else "runs-case.json")))
    total = 0
    for run, v in sorted(key.items()):
        f = flags(os.path.expanduser(f"~/.claude/blind-runs/{date}-{run}"), v["skill"], v["case"])
        total += len(f)
        if f:
            print(run, len(f), "flags")
            for k, x in f:
                print("   ", k, x[:170])
    print("total flags:", total)
