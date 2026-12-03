"""Write snap/pr6462-at-T.json: the PR as `gh pr view` showed it at 2026-08-17 17:57 UTC."""
import json, pathlib, sys
sharing = []
p = pathlib.Path("raw/sharing-at-T.tsv")
for line in p.read_text().splitlines() if p.exists() else []:
    n, title, files = line.split("\t")
    sharing.append({"number": int(n), "title": title, "note": "changes " + ", ".join(files.split())})
snap = {
 "number": 6462, "url": "https://github.com/openmrs/openmrs-core/pull/6462",
 "title": "TRUNK-6765: Replace Joda-Time with java.time and drop the dependency",
 "body": pathlib.Path("snap/pr6462-body-at-T.md").read_text(),
 "author": {"login": "mak-win"}, "state": "OPEN", "isDraft": False, "createdAt": "2026-08-17T13:47:44Z",
 "baseRefName": "master", "headRefName": "TRUNK-6765", "headRepositoryOwner": {"login": "mak-win"},
 "headRefOid": "958979fbfa39b3b193a24a2139210abddebc69a3", "additions": 90, "deletions": 30, "changedFiles": 4,
 "files": [
  {"path": "api/pom.xml", "additions": 1, "deletions": 4},
  {"path": "api/src/main/java/org/openmrs/util/ConceptReferenceRangeUtility.java", "additions": 19, "deletions": 3},
  {"path": "api/src/test/java/org/openmrs/util/ConceptReferenceRangeUtilityTest.java", "additions": 69, "deletions": 17},
  {"path": "bom/pom.xml", "additions": 1, "deletions": 6}],
 "commits": [{"oid": "958979fbfa39b3b193a24a2139210abddebc69a3", "messageHeadline": "TRUNK-6765: Replace Joda-Time with java.time", "committedDate": "2026-08-14T18:48:07Z"}],
 "labels": [], "closingIssuesReferences": [], "mergeable": "MERGEABLE",
 "statusCheckRollup": [
  {"name": "Build with Maven (workflow run; waiting on approval: no job has run on this head)", "status": "COMPLETED", "conclusion": "ACTION_REQUIRED"},
  {"name": "CodeQL (workflow run; waiting on approval)", "status": "COMPLETED", "conclusion": "ACTION_REQUIRED"},
  {"name": "OWASP Dependency Check (workflow run; waiting on approval)", "status": "COMPLETED", "conclusion": "ACTION_REQUIRED"},
  {"name": "SonarCloud Code Analysis", "status": "COMPLETED", "conclusion": "SUCCESS"},
  {"name": "SonarCloud", "status": "COMPLETED", "conclusion": "SUCCESS"}],
 "reviews": [], "reviewDecision": "REVIEW_REQUIRED", "comments": [], "inlineReviewComments": [],
 "openPullRequestsSharingAPath": sharing,
}
pathlib.Path("snap/pr6462-at-T.json").write_text(json.dumps(snap, indent=1))
print("snapshot written; sharing PRs:", [s["number"] for s in sharing])
