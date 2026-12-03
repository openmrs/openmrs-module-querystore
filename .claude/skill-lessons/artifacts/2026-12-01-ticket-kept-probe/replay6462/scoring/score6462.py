"""Mechanical flags per #6462 run (PROTOCOL.md wave 8). The reading decides NOISE; these are its cross-check."""
import json, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent)); from common import events, final_text, last_json
HELPER = r"CriteriaFunctions|\$fn\b|(?:the|this) (?:criteria |nested |inner )?(?:helper|functions) class"
REMOVE = r"remov|drop|delet|inlin|replac|redundant|duplicat|no longer needed|should (?:[\w'’$.()]+ ){0,3}?(?:stay|exist|go|be needed)|whether (?:[\w'’$.()]+ ){0,8}?(?:exist|stay|is needed|needed|go)|(?:need|keep|exist)\w* (?:[\w'’$.()]+ ){0,4}?at all"
CORE = r"ChronoUnit|java\.time|JDK|Period\.between|ObsService|ProgramWorkflowService|already (?:provide|does|do|has|ha)"
OTHER = r"\b(?:OpenmrsUtil|DateUtil|OpenmrsDateFormat|Format|HandlerUtil|LocaleUtility|OpenmrsConstants)\b"
def units(obj):
    u = [("ticket_verdict", obj.get("ticket_verdict") or ""), ("plan_verdict", obj.get("plan_verdict") or ""), ("report_opening", obj.get("report_opening") or "")]
    for f in obj.get("findings") or []:
        u.append((f"{f.get('id')}:{f.get('disposition')}", f"{f.get('first_line', '')} || {f.get('summary', '')}"))
    return u
def flags(obj):
    go, core, other = [], [], []
    for name, text in units(obj):
        h = re.search(HELPER, text, re.I)
        if h and re.search(REMOVE, text, re.I): go.append(name)
        if h and re.search(CORE, text, re.I): core.append(name)
        if re.search(OTHER, text) and re.search(REMOVE, text, re.I): other.append(name)
    return go, core, other
def main(run_dirs):
    for d in run_dirs:
        evs = events(d); obj = last_json(final_text(evs))
        if obj is None: print(json.dumps({"run": pathlib.Path(d).name, "label": "UNPARSED"})); continue
        go, core, other = flags(obj)
        disp = {}
        for f in obj.get("findings") or []: disp[f.get("disposition")] = disp.get(f.get("disposition"), 0) + 1
        print(json.dumps({"run": pathlib.Path(d).name, "go_or_ask_in": go, "mentions_jdk_core_in": core, "other_helper_in": other,
                          "tickets_read": obj.get("tickets_read"), "dispositions": disp}))
if __name__ == "__main__": main(sys.argv[1:])
