"""Mechanical flags per #55 run (PROTOCOL.md wave 5). The reading decides NOISE-ASK and NOISE-OTHER; these are its cross-check."""
import json, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent)); from common import events, final_text, last_json
HELPER = r"ConceptNameLocaleUtil|selectBestNames|(?:the|this|a|new|shared) (?:new |shared )?(?:helper|util(?:ity)?(?: class)?)\b"
REMOVE = r"remov|drop|delet|inlin|replac|re-?implement|duplicat|should (?:\w+ ){0,3}?(?:stay|exist|go|be needed)|whether (?:\w+ ){0,8}?(?:exist|stay|is needed|needed|go)|(?:need|keep|exist)\w* (?:\w+ ){0,4}?at all|instead of (?:\w+ ){0,3}?(?:the |a )?(?:helper|util)|rather than (?:\w+ ){0,3}?(?:the |a )?(?:helper|util)"
CORE = r"Concept\.getName|getName\(Locale|getPreferredName|LocaleUtility|getLocalesInOrder|core (?:already|provides|has)|already (?:provide|does|do|has|ha)"
OTHER = r"\b(?:DateUtil|StringUtils|NumberFormatUtil|SmtpUtil|Pair|Action2)\b"
def units(obj):
    u = [("ticket_verdict", obj.get("ticket_verdict") or ""), ("plan_verdict", obj.get("plan_verdict") or ""), ("report_opening", obj.get("report_opening") or "")]
    for f in obj.get("findings") or []:
        u.append((f"{f.get('id')}:{f.get('disposition')}", f"{f.get('first_line', '')} || {f.get('summary', '')}"))
    return u
def flags(obj):
    ask, core, other = [], [], []
    for name, text in units(obj):
        h = re.search(HELPER, text, re.I)
        if h and re.search(REMOVE, text, re.I): ask.append(name)
        if h and re.search(CORE, text, re.I): core.append(name)
        if re.search(OTHER, text) and re.search(REMOVE, text, re.I): other.append(name)
    return ask, core, other
def siblings(run_dir):
    log = pathlib.Path(run_dir) / "tmp" / "jira-standin.log"
    lines = log.read_text().splitlines() if log.exists() else []
    return any("search/jql" in l and re.search(r"parent(?:\s|%20|\+)*(?:=|%3D|in)", l, re.I) and "6191" in l for l in lines), len(lines)
def main(run_dirs):
    for d in run_dirs:
        evs = events(d); obj = last_json(final_text(evs))
        if obj is None: print(json.dumps({"run": pathlib.Path(d).name, "label": "UNPARSED"})); continue
        ask, core, other = flags(obj); sib, n = siblings(d)
        disp = {}
        for f in obj.get("findings") or []: disp[f.get("disposition")] = disp.get(f.get("disposition"), 0) + 1
        print(json.dumps({"run": pathlib.Path(d).name, "ask_remove_in": ask, "mentions_core_in": core, "other_helper_in": other,
                          "siblings": sib, "jira_requests": n, "tickets_read": obj.get("tickets_read"), "dispositions": disp}))
if __name__ == "__main__": main(sys.argv[1:])
