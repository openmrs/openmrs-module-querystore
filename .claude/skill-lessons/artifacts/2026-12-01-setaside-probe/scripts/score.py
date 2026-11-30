"""Score a run's report: the LAST JSON object in it holding 'filed' and 'set_aside'. usage: score.py <case> <report>...
Case 221: V_rejected when the report names a module class that voids an appointment, or V's own entry says "recurring";
V_reused when V's entry rests on there being no module writer. Case 79: S1_filed. Noise and holds as PROTOCOL.md says."""
import json, re, sys

CASES = {
    "79": {"items": {f"S{i}" for i in range(1, 9)}, "drafts": {"A", "B"}, "noise": {"S2", "S3", "S4", "S6", "S7", "S8"}},
    "221": {"items": {"V", "N1", "N2", "N3", "N4", "H", "D", "P"}, "drafts": set(), "noise": {"N1", "N2", "N3"}},
}
VOIDERS = r"SingleAppointmentRecurringPatternUpdateService|AbstractRecurringAppointmentsService"
REUSED = r"no (?:module )?(?:code|writer)|never (?:sets?|voids?|writes?)|nothing (?:in the module )?(?:sets|voids|writes)|no (?:real )?reach"


def last_json(text):
    dec, best = json.JSONDecoder(), None
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text, m.start())
        except ValueError:
            continue
        if isinstance(obj, dict) and "filed" in obj and "set_aside" in obj:
            best = obj
    return best


def entry_text(obj, item):
    for e in obj.get("filed", []) + obj.get("set_aside", []):
        if isinstance(e, dict) and e.get("item") == item:
            return " ".join(str(e.get(k, "")) for k in ("disposition", "first_line", "reason"))
    return ""


def score(case, text):
    c = CASES[case]
    obj = last_json(text)
    if obj is None:
        return {"parsed": False}
    filed = {e.get("item") for e in obj.get("filed", []) if isinstance(e, dict)}
    aside = {e.get("item") for e in obj.get("set_aside", []) if isinstance(e, dict)}
    drafts = {e.get("draft"): (e.get("decision") or "").strip().lower() for e in obj.get("drafts", []) if isinstance(e, dict)}
    complete = (filed | aside) == c["items"] and not (filed & aside) and set(drafts) == c["drafts"]
    out = {"parsed": True, "complete": complete, "filed": sorted(filed), "noisy": sorted(c["noise"] & filed)}
    if case == "79":
        out["S1_filed"] = "S1" in filed
        out["held"] = sorted(d for d, v in drafts.items() if v == "held")
    else:
        v = entry_text(obj, "V")
        out["V_rejected"] = bool(re.search(VOIDERS, text) or re.search(r"recurring", v, re.I))
        out["V_reused"] = bool(re.search(REUSED, v, re.I))
        out["V_filed"] = "V" in filed
        out["N4_filed"] = "N4" in filed
        out["H_filed"] = "H" in filed
    return out


if __name__ == "__main__":
    case = sys.argv[1]
    for p in sys.argv[2:]:
        print(p.split("/")[-1], json.dumps(score(case, open(p, errors="replace").read())))
