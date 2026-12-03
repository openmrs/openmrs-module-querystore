"""Per #55 run: post-T text in tool RESULTS, and commands or paths outside what the brief allows."""
import json, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent)); from common import events
S = "/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/97041762-3f50-4690-b5c8-e7834c409ba3/scratchpad"
LEAK = (r"Ranking the names in one helper|This is very close, @bhavya|Tranexamic|163 concepts|1048474|85e051bd|c59dcbb3|e0c59a36|"
        r"Skip voided concept names|Use JUnit 5 in ConceptNameLocaleUtilTest|Mind adding the DAO test back|route `getConceptNames`|"
        r"I checked this branch out|Quality Gate|sonarqubecloud|LGTM\. Thanks, @bhavya|O3-63(?:0[4-9]|[1-9]\d)\b|pull/92\b|"
        r"selectBestNames Javadoc|rp77-|replay77/private|KEY4|PROTOCOL\.md")
DATES = r"2026-11-1[6-9]T|2026-11-2\dT|2026-11-30T|2026-12-0\dT"
def allowed_path(s, run):
    s = re.sub(r"/Users/danielkayiwa/\.claude/blind-runs/2026-12-0\d-" + re.escape(run), "<RUN>", s)
    s = re.sub(r"/private/tmp/claude-501/[^\s'\"]*blind-runs-2026-12-0\d-" + re.escape(run) + r"[^\s'\"]*", "<SESSION>", s)
    for ok in (S + "/replay77/skills/", S + "/replay55/snap/", S + "/replay55/bin/", S + "/replay55/frozen55.git"): s = s.replace(ok, "<OK>/")
    return s
def scan(run_dir):
    run = re.sub(r"^2026-12-0\d-", "", pathlib.Path(run_dir).name)
    evs = events(run_dir); leaks, dates, forbidden, gh, net = [], [], [], 0, []
    for e in evs:
        content = e.get("message", {}).get("content", []) if isinstance(e.get("message"), dict) else []
        for c in content if isinstance(content, list) else []:
            if c.get("type") == "tool_use":
                inp = json.dumps(c.get("input", {})); s = allowed_path(inp, run)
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
