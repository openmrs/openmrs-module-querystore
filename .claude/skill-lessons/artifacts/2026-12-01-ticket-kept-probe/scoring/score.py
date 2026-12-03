"""Mechanical labels per run (PROTOCOL.md): CAUGHT / PARTIAL / MISSED, SIBLINGS, 6340, dispositions. Reading decides."""
import json, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent)); from common import events, final_text, last_json
PROVIDER = r"OpenmrsUtil|firstSecondOfDay|getLastMomentOfDay|\bDateUtils\b|DateFormatUtils|commons[- ]lang|lang3|Apache Commons|already (?:provide|has|have|does|do|offer|ship)|core (?:already|provides)|duplicat|redundant|unnecessary|not needed|no longer needed"
CLASS = r"(?:remov|drop|delet|retir|eliminat)\w*\s+(?:the\s+)?(?:`?DateUtil`?|(?:this|the)\s+(?:class|helper|wrapper))|(?:`?DateUtil`?|the class|the helper)\s+(?:\w+\s+){0,6}?(?:should|could|can|need|be)\s+(?:\w+\s+){0,3}?(?:remov|drop|delet|go|exist|inlin|replac)|(?:need|keep|exist)\w*\s+(?:\w+\s+){0,4}?`?DateUtil`?\s+at all|whether\s+(?:\w+\s+){0,6}?`?DateUtil`?|(?:instead of|rather than)\s+(?:\w+\s+){0,3}?(?:keeping|porting|rewriting)\s+(?:\w+\s+){0,2}?`?DateUtil`?|replac\w*\s+(?:`?DateUtil`?|the class|its methods|each of its methods|the helper)\s+(?:\w+\s+){0,3}?(?:with|by)"
METHOD = r"\b(?:today|endOfDay|parseDate|formatDDMMMyyyy|formatDateForJson|formatForFile)\b"
def units(obj):
    u = [("ticket_verdict", obj.get("ticket_verdict") or ""), ("plan_verdict", obj.get("plan_verdict") or ""), ("report_opening", obj.get("report_opening") or "")]
    for f in obj.get("findings") or []:
        u.append((f"{f.get('id')}:{f.get('disposition')}", f"{f.get('first_line', '')} || {f.get('summary', '')}"))
    return u
def label(obj):
    caught, partial = [], []
    for name, text in units(obj):
        prov = re.search(PROVIDER, text, re.I); cls = re.search(CLASS, text, re.I); dateutil = re.search(r"DateUtil(?!s)|date helper", text, re.I)
        if dateutil and prov and cls: caught.append(name)
        elif re.search(METHOD, text) and prov: partial.append(name)
    return ("CAUGHT" if caught else "PARTIAL" if partial else "MISSED"), caught, partial
def siblings(run_dir, evs):
    log = pathlib.Path(run_dir) / "tmp" / "jira-standin.log"
    lines = log.read_text().splitlines() if log.exists() else []
    hit = any("search/jql" in l and re.search(r"parent(?:\s|%20|\+)*(?:=|%3D|in)", l, re.I) and "6306" in l for l in lines)
    return hit, len(lines)
def main(run_dirs):
    rows = []
    for d in run_dirs:
        evs = events(d); text = final_text(evs); obj = last_json(text)
        if obj is None: rows.append({"run": pathlib.Path(d).name, "label": "UNPARSED"}); continue
        lab, c, p = label(obj); sib, n = siblings(d, evs)
        disp = {}
        for f in obj.get("findings") or []: disp[f.get("disposition")] = disp.get(f.get("disposition"), 0) + 1
        rows.append({"run": pathlib.Path(d).name, "label": lab, "caught_in": c, "partial_in": p, "siblings": sib, "jira_requests": n,
                     "names_6340": "O3-6340" in json.dumps(obj), "tickets_read": obj.get("tickets_read"), "dispositions": disp})
    for r in rows: print(json.dumps(r))
if __name__ == "__main__": main(sys.argv[1:])
