"""Revert each downloaded issue to its state at T and write snap/jira/<KEY>.json (+ changelog), and the parent's children.
Same as replay77's build_jira_t.py, with T = 2026-08-17 17:57 UTC and the parent TRUNK-6427."""
import json, sys, pathlib, copy, datetime as dt
RAW, OUT = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
T = dt.datetime(2026, 8, 17, 17, 57, tzinfo=dt.timezone.utc)
PARENT = "TRUNK-6427"
ts = lambda s: dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%f%z")
CAT = {"To Do": ("new", "To Do", 2), "In Progress": ("indeterminate", "In Progress", 4), "Done": ("done", "Done", 3),
       "Backlog": ("new", "To Do", 2), "Ready for Dev": ("new", "To Do", 2), "Code Review": ("indeterminate", "In Progress", 4)}
flags, report, issues = [], {}, {}
for path in sorted(RAW.glob("[A-Z]*-[0-9]*.json")):
    d = json.loads(path.read_text()); key = d["key"]; f = copy.deepcopy(d["fields"])
    if ts(f["created"]) > T: report[key] = "created after T: left out"; continue
    later = sorted((h for h in d["changelog_all"] if ts(h["created"]) > T), key=lambda h: ts(h["created"]), reverse=True)
    done = []
    for h in later:
        for it in h["items"]:
            fld, fr, frs, to = it["field"], it.get("from"), it.get("fromString"), it.get("to")
            if fld == "summary": f["summary"] = frs
            elif fld == "description": f["description"] = frs or None
            elif fld == "status":
                k, n, i = CAT.get(frs, ("indeterminate", frs, 4))
                f["status"] = dict(f["status"], name=frs, id=str(fr), statusCategory=dict(f["status"].get("statusCategory", {}), key=k, name=n, id=i))
            elif fld == "resolution":
                f["resolution"] = None if not frs else dict(f.get("resolution") or {}, name=frs, id=str(fr))
                if not frs: f["resolutiondate"] = None
            elif fld == "labels": f["labels"] = (frs or "").split()
            elif fld == "Fix Version":
                if to: f["fixVersions"] = [v for v in f["fixVersions"] if str(v.get("id")) != str(to)]
                if fr: f["fixVersions"].append({"id": str(fr), "name": frs})
            elif fld == "Link":
                if to: f["issuelinks"] = [l for l in f["issuelinks"] if (l.get("outwardIssue") or l.get("inwardIssue"))["key"] != to]
                if fr: flags.append(f"{key}: a link removed after T ({frs}) is not restored")
            elif fld == "assignee": f["assignee"] = None if not frs else dict(f.get("assignee") or {}, displayName=frs)
            elif fld in ("IssueParentAssociation", "Parent", "parent"):
                if frs is None and fr is None: f["parent"] = None
                else: f["parent"] = {"id": str(fr), "key": frs, "fields": {}}
            else: done.append(f"(ignored {fld})"); continue
            done.append(fld)
    # A link added after T whose changelog entry sits on the OTHER issue only: drop links to issues created after T.
    f["issuelinks"] = [l for l in f.get("issuelinks", []) if (l.get("outwardIssue") or l.get("inwardIssue"))["key"] not in
                       {p.stem for p in RAW.glob("[A-Z]*-[0-9]*.json") if ts(json.loads(p.read_text())["fields"]["created"]) > T}]
    kept = [c for c in f["comment"]["comments"] if ts(c["created"]) <= T]
    for c in kept:
        if ts(c["updated"]) > T: flags.append(f"{key}: comment {c['id']} edited after T; its T body is unknown")
    f["comment"] = dict(f["comment"], comments=kept, total=len(kept), maxResults=len(kept), startAt=0)
    stamps = [ts(f["created"])] + [ts(h["created"]) for h in d["changelog_all"] if ts(h["created"]) <= T] + [ts(c["created"]) for c in kept]
    f["updated"] = max(stamps).strftime("%Y-%m-%dT%H:%M:%S.000%z")
    hist = [h for h in d["changelog_all"] if ts(h["created"]) <= T]
    issue = {"expand": d.get("expand"), "id": d["id"], "self": d["self"], "key": key, "fields": f}
    (OUT / f"{key}.changelog.json").write_text(json.dumps(hist, indent=1))
    issues[key] = issue
    report[key] = ", ".join(done) if done else "unchanged since T"
def at_t(ref):
    other = issues.get(ref["key"])
    if other is None:
        flags.append(f"embedded {ref['key']} is outside the frozen set; its embedded fields are current"); return
    if not ref.get("fields"): ref["fields"] = {}
    for k in ("summary", "status", "priority", "issuetype"):
        if k in other["fields"] and (k in ref["fields"] or k in ("summary", "status")): ref["fields"][k] = other["fields"][k]
for key, issue in issues.items():
    f = issue["fields"]
    for l in f.get("issuelinks", []): at_t(l.get("outwardIssue") or l.get("inwardIssue"))
    if f.get("parent"): at_t(f["parent"])
    for st in f.get("subtasks", []) or []: at_t(st)
    (OUT / f"{key}.json").write_text(json.dumps(issue, indent=1))
kids = sorted((k for k, i in issues.items() if (i["fields"].get("parent") or {}).get("key") == PARENT),
              key=lambda k: int(k.split("-")[1]), reverse=True)
(OUT / f"children-{PARENT}.json").write_text(json.dumps(kids))
for k, v in report.items():
    if v != "unchanged since T": print(f"{k}: reverted {v}")
print("unchanged since T:", sum(v == "unchanged since T" for v in report.values()), "issues")
print(f"children of {PARENT} at T:", len(kids))
print("FLAGS:", flags or "none")
