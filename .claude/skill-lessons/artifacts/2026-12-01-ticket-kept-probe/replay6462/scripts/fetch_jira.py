"""Fetch the JIRA issues the #6462 replay can reach, with changelogs, into raw/jira/ (current state; reverted to T later).
Same as replay77's fetch_jira.py, with the ticket TRUNK-6765 and its parent TRUNK-6427."""
import json, sys, urllib.request, urllib.parse, pathlib
out = pathlib.Path(sys.argv[1])
BASE = "https://openmrs.atlassian.net/rest/api/2"
TICKET, PARENT = "TRUNK-6765", "TRUNK-6427"
FIELDS = "summary,description,status,comment,labels,fixVersions,parent,issuelinks,created,updated,issuetype,assignee,reporter,priority,resolution,resolutiondate,components"
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=60) as r:
        return json.load(r)
def changelog(key):
    items, start = [], 0
    while True:
        d = get(f"{BASE}/issue/{key}/changelog?startAt={start}&maxResults=100")
        items += d["values"]; start += len(d["values"])
        if d.get("isLast", True) or not d["values"]: return items
kids = get("https://openmrs.atlassian.net/rest/api/3/search/jql?" + urllib.parse.urlencode(
    {"jql": f"parent={PARENT} ORDER BY key", "fields": "summary,created,status", "maxResults": 100}))
(out / "children-now.json").write_text(json.dumps(kids, indent=1))
keys = {PARENT, TICKET} | {i["key"] for i in kids["issues"]}
first = get(f"{BASE}/issue/{TICKET}?fields={FIELDS}")
keys |= {(l.get("outwardIssue") or l.get("inwardIssue"))["key"] for l in first["fields"]["issuelinks"]}
par = get(f"{BASE}/issue/{PARENT}?fields={FIELDS}")
keys |= {(l.get("outwardIssue") or l.get("inwardIssue"))["key"] for l in par["fields"]["issuelinks"]}
for k in sorted(keys):
    issue = get(f"{BASE}/issue/{k}?fields={FIELDS}")
    issue["changelog_all"] = changelog(k)
    (out / f"{k}.json").write_text(json.dumps(issue, indent=1))
    print(k, issue["fields"]["created"][:16], len(issue["changelog_all"]), "histories |", issue["fields"]["summary"][:80])
print("children now:", len(kids["issues"]), "| isLast:", kids.get("isLast"), "| nextPageToken:", bool(kids.get("nextPageToken")))
