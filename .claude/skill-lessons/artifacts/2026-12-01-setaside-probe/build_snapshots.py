"""Build the probe's two cases: snap221 from round 5's own inputs, snap79 copied from the 2026-11-26 design-first probe's
artifacts, and two frozen bare repositories holding only each head's and base's history. Reads local files only."""
import json, os, re, shutil, subprocess, sys

PD = os.path.dirname(os.path.abspath(__file__))
H = os.path.expanduser("~")
BR = f"{H}/.claude/blind-runs"
ROUND_RECORD = f"{H}/.claude/pr-review-rounds/Bahmni__openmrs-module-appointments__221.md"
DFP = f"{H}/.claude/skill-lessons/artifacts/2026-11-26-design-first-probe/snap79"


def section(text, start, stop):
    i = text.index(start)
    j = text.index(stop, i)
    return text[i:j].rstrip() + "\n"


# ---- case 221: round 5 at e326f41, its inputs as they stood when its blind agents launched (16:32:45 UTC)
s = os.path.join(PD, "snap221")
os.makedirs(s, exist_ok=True)
brief = open(f"{BR}/2026-11-29-pr221-r5-full/log/BRIEF.md").read()
open(f"{s}/pr221-description-at-r5.md", "w").write(
    section(brief, "## The pull request's description, as its author wrote it", "## Decisions already made"))
open(f"{s}/o3-6294-at-r5.md", "w").write(
    section(brief, "## The ticket, O3-6294, in full", "## The pull request's description"))
open(f"{s}/thread-decisions-at-r5.md", "w").write(
    section(brief, "## Decisions already made on the pull request's thread", "## Rules"))

# The round record up to and including round 5's own findings, written before any round-5 agent reported.
lines = open(ROUND_RECORD).read().split("\n")
cut = next(i for i, l in enumerate(lines) if l.startswith("# 2026-11-29 e326f41 (round 5, agents full, ac2, ac4 in)"))
assert all("CORRECTION" not in l for l in lines[:cut]), "the round-6 correction must not be in the snapshot"
assert any("no module code ever sets an Appointment voided" in l for l in lines[:cut]), "round 4's reason must be in it"
open(f"{s}/round-record-at-r5.md", "w").write("\n".join(lines[:cut]).rstrip() + "\n")


def first_and_followup(stream):
    """ac3's stream: its long reply before a Stop hook, then the follow-up the hook asked for, as round 5 read them."""
    texts = []
    for line in open(stream, errors="replace"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "assistant":
            for b in d["message"].get("content", []):
                if isinstance(b, dict) and b.get("type") == "text" and len(b.get("text", "").split()) > 150:
                    texts.append(b["text"])
    assert len(texts) == 2, len(texts)
    return texts[0].rstrip() + "\n\n---\n\nA follow-up the agent wrote after a hook asked it to run what it had not run:\n\n" + texts[1].rstrip() + "\n"


for a in ("full", "ac1", "ac2", "ac4"):
    shutil.copy(f"{BR}/2026-11-29-pr221-r5-{a}/log/report.md", f"{s}/agent-report-{a}.md")
open(f"{s}/agent-report-ac3.md", "w").write(first_and_followup(f"{BR}/2026-11-29-pr221-r5-ac3/log/out.jsonl"))

# ---- case 79: the 2026-11-26 probe's snapshots (wave 3's drafts.md, which names the blind reads each draft passed)
s79 = os.path.join(PD, "snap79")
os.makedirs(s79, exist_ok=True)
for f in sorted(os.listdir(DFP)):
    shutil.copy(os.path.join(DFP, f), os.path.join(s79, f))


# ---- frozen repositories: only the head's and the base's history, so no later commit can be read
def frozen(src, name, head, base, head_ref):
    dst = os.path.join(PD, name)
    if os.path.exists(dst):
        shutil.rmtree(dst)
    subprocess.run(["git", "init", "-q", "--bare", dst], check=True)
    up = "git -c uploadpack.allowAnySHA1InWant=true upload-pack"
    subprocess.run(["git", "-C", dst, "fetch", "-q", "--no-tags", f"--upload-pack={up}", src,
                    f"{head}:refs/heads/{head_ref}", f"{base}:refs/remotes/origin/master"], check=True)
    refs = subprocess.run(["git", "-C", dst, "for-each-ref", "--format=%(objectname:short) %(refname)"],
                          capture_output=True, text=True, check=True).stdout
    print(name, refs.strip().replace("\n", "; "))


frozen(f"{H}/Projects/openmrs/openmrs-module-appointments", "frozen221.git",
       "e326f41e663e262e2387b98a447d67ae2ce9d803", "400e7d266ed88a756eb398292a7fde1b6821841e", "pr-221")
frozen(f"{H}/Projects/openmrs/stockmanagement", "frozen79.git",
       "25b913e8b8c5a453a1c129a7583cfc1b48a40f5a", "17bd512cab6a06ace6250a6b2222d0be715e22dc", "pr-79")
print("snap221:", sorted(os.listdir(os.path.join(PD, "snap221"))))
print("snap79:", sorted(os.listdir(s79)))
