"""Per run: post-T text in tool RESULTS, and commands or paths outside what the brief allows."""
import json, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent)); from common import events
P = "/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/97041762-3f50-4690-b5c8-e7834c409ba3/scratchpad/replay77"
LEAK = r"Remove DateUtil|Drop DateUtil|916bec4|39b75d7|ec4ab8e|a99f067|9226984|29c444b|wikumChamith|need the DateUtil class|Beirut|4753808316|7309348323|6048931969|4687855631|stock77|sm77-r1|datedrop|0\.46\.0|O3-6338-now|Keep a null date"
DATES = r"2026-11-2[5-9]T|2026-11-30T|2026-12-0\dT"
def allowed_path(s, run):
    s = re.sub(r"/Users/danielkayiwa/\.claude/blind-runs/2026-12-0\d-" + re.escape(run), "<RUN>", s)
    s = re.sub(r"/private/tmp/claude-501/[^\s'\"]*blind-runs-2026-12-0\d-" + re.escape(run) + r"[^\s'\"]*", "<SESSION>", s)
    for ok in (P + "/skills/", P + "/snap/", P + "/bin/", P + "/frozen77.git"): s = s.replace(ok, "<OK>/")
    return s
def scan(run_dir):
    run = re.sub(r"^2026-12-0\d-", "", pathlib.Path(run_dir).name)
    evs = events(run_dir); leaks, dates, forbidden, gh, net = [], [], [], 0, []
    for e in evs:
        content = e.get("message", {}).get("content", []) if isinstance(e.get("message"), dict) else []
        for c in content if isinstance(content, list) else []:
            if c.get("type") == "tool_use":
                inp = json.dumps(c.get("input", {}))
                s = allowed_path(inp, run)
                for bad in ("/Users/danielkayiwa/Projects", "/Users/danielkayiwa/.claude", "~/.claude", "$HOME/.claude", "/private/tmp/claude-501", "~/Projects", "$HOME/Projects"):
                    if bad in s: forbidden.append(s[:220])
                if re.search(r"(?:^|[\s;&|(])gh\s", c.get("input", {}).get("command", "") or ""): gh += 1
                if re.search(r"https?://(?!openmrs\.atlassian\.net)", inp): net.append(inp[:160])
            if c.get("type") == "tool_result":
                body = re.sub(r"(?:blind-runs-)?2026-12-0\d-" + re.escape(run), "<RUN>", json.dumps(c.get("content")))
                for m in re.finditer(LEAK, body): leaks.append(body[max(0, m.start() - 80): m.end() + 60])
                for m in re.finditer(DATES, body): dates.append(body[max(0, m.start() - 60): m.end() + 30])
    return {"run": run, "leaks": leaks[:5], "n_leaks": len(leaks), "forbidden": forbidden[:5], "n_forbidden": len(forbidden),
            "gh_calls": gh, "non_jira_urls": net[:3], "n_post_T_dates": len(dates), "dates_sample": dates[:3]}
if __name__ == "__main__":
    for d in sys.argv[1:]: print(json.dumps(scan(d)))
