#!/usr/bin/env python3
"""Mine past pr-review sessions for lessons: skill-retro's mining mode.

Stages run in order, and each skips work whose outputs already exist, so a run stopped by a usage
limit resumes where it stopped:
  scan      pr-review sessions with entries inside the window (since, until]
  corpus    date-ordered chunks: the owner's typed messages, each session's text, every subagent's
            brief and report (a background agent's report arrives as a task notification)
  measure   time to first report, context fill, compactions, refuter verdicts
  github    PR outcomes: threads, reactions, PRs closed unmerged, other reviewers' later comments
  memories  project memories changed inside the window (from --memories-since, for a backfill, which window.json
            keeps for a resumed run) that carry a review lesson or a build, probe, shell or tooling one; a lesson
            kept only there reaches one folder
  challenges every time the owner challenged a pick ("are you sure", "best and most generic") in any session,
            not only reviews, with the reply's opening: how often a pick went out before it was refuted
  agents    headless readers, outcomes judges, memory readers, a skill auditor, synthesizers, and the
            two final mergers (skill text, machinery)
A run's folder (~/.claude/pr-review-mining/<date>/) holds window.json, its fixed window. With no
arguments the command resumes the newest unfinished run, else starts a new one at the watermark
~/.claude/pr-review-mining/MINED; `--out <folder>` resumes that folder's run, whatever started it. Only a
complete run that started from the watermark moves it, to the end of its window, and only while the watermark
still marks that start; a run given --since or --until (a test, a re-mine) leaves it alone.
The agents get Read, Grep and Glob only: they read untrusted text (PR comments, transcripts) and
must not be able to post, push or delete. Nothing here edits a skill.

`--self-test` checks each measurement against synthetic transcripts with known answers, including
the traps that once produced plausible wrong numbers. Run it after any edit to this file.
"""
import sys
sys.dont_write_bytecode = True
import argparse, collections, concurrent.futures as cf, contextlib, datetime as dt, difflib, glob, hashlib, io, json, os, re
import shlex, shutil, subprocess, tempfile, time, urllib.parse

HOME = os.path.expanduser('~')
PROJECTS = os.path.join(HOME, '.claude', 'projects')
MINE_ROOT = os.path.join(HOME, '.claude', 'pr-review-mining')
WATERMARK = os.path.join(MINE_ROOT, 'MINED')
PRS_FILE = os.path.join(HOME, '.claude', 'skill-lessons', 'confidential', 'PRS')
SKILLS = os.path.join(HOME, '.claude', 'skills')
LESSONS = os.path.join(HOME, '.claude', 'skill-lessons')
BRIEFS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'briefs')

MARK = re.compile(r'^Base directory for this skill: \S*/skills/(?P<skill>[\w.-]+)')
ARGS = re.compile(r'Arguments: `(?P<a>[^`]*)`')
PULL = re.compile(r'github\.com/([\w.-]+)/([\w.-]+)/pull/(\d+)')
SKIP = ('base directory for this skill', '<command-', 'this session is being continued', '<task-notification>',
        'caveat:', '<local-command', '<system-reminder>', '[request interrupted')
REFUTER_BRIEF = re.compile(r'refut|adversar|try to break|break (it|this|these|each)|challenge each', re.I)
VERDICTS = [('REFUTED', r'\bREFUTED\b|\brefuted\b|\bRefuted\b'),
            ('WEAKENED', r'\bWEAKENED\b|\bweakened\b|\bWeakened\b|overstat'),
            ('HELD', r'\bSTANDS\b|\bHOLDS\b|\bholds\b|\bstands\b|\bsurvives\b'),
            ('WRONG', r"\bwrong\b|incorrect|does not hold|doesn.t hold|is false")]
REVIEWISH = re.compile(r'review|refut|reviewer|comment|post(ing|ed)? (on|to) (the )?(pr|pull)|maintainer|approv|nitpick', re.I)
# Build, probe, shell and tooling lessons. REVIEWISH alone skipped every such memory, so the ~/.OpenMRS flag, the -Dtest
# trap and the git grep -E \b trap stayed in one folder each while sessions elsewhere broke them (2026-11-20 retro); the
# git grep trap had been learned separately in four folders.
TOOLISH = re.compile(r'\b(?:mvn|maven|gradle|surefire|-Dtest|builds?|probes?|rigs?|standalone|docker|worktrees?|grep|sed|shell|'
                     r'bash|zsh|curl|jdk|classpath|lib-cache|wait loops?|scratchpad|tmp)\b', re.I)
CHALLENGE = re.compile(r'\b(?:are you (?:absolutely |very |really |100% )*sure|very,? very sure|absolutely sure|'
                       r'(?:is|was) (?:this|that|it) (?:really )?the best|best and (?:the )?most generic|the most generic)\b', re.I)
ASYNC_ACK = 'Async agent launched'
READ_ONLY = ['Read', 'Grep', 'Glob']
DENY = ['Write', 'Edit', 'NotebookEdit', 'WebFetch', 'WebSearch', 'Agent', 'Task', 'Skill', 'Workflow']


def T(s):
    """An ISO time as an aware datetime. A time with no zone, such as `--since 2026-10-19`, is read as UTC,
    as the transcripts and the watermark are; read as local, it shifted the window and then failed to compare."""
    t = dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def whole(s):
    """An ISO time cut to the whole second: how window.json and the watermark store it."""
    return T(s).replace(microsecond=0)


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def texts(content):
    if isinstance(content, str):
        return [content]
    return [x.get('text') or '' for x in content or [] if isinstance(x, dict) and x.get('type') == 'text']


def entries(path, until=None):
    """(index, entry) in file order, stopping at the first entry stamped after `until`."""
    with open(path, errors='replace') as fh:
        for i, line in enumerate(fh):
            try:
                d = json.loads(line)
            except Exception:
                continue
            if until and d.get('timestamp') and T(d['timestamp']) > until:
                return
            yield i, d


def typed_text(d):
    """The owner's typed text in a user entry, or None (tool results, meta notices, harness text)."""
    if d.get('type') != 'user' or d.get('isMeta'):
        return None
    c = (d.get('message') or {}).get('content')
    if isinstance(c, list) and any(isinstance(x, dict) and x.get('type') == 'tool_result' for x in c):
        return None
    t = ' '.join(s.strip() for s in texts(c) if s.strip())
    return t if t and not t.lower().startswith(SKIP) else None


# ---------------------------------------------------------------- scan
def scan_file(path):
    launches, first_ts, last_ts = [], None, None
    for i, d in entries(path):
        ts = d.get('timestamp')
        if ts:
            first_ts = first_ts or ts
            last_ts = ts
        if d.get('type') != 'user':
            continue
        for tx in texts((d.get('message') or {}).get('content')):
            m = MARK.match(tx)
            if m and m.group('skill') == 'pr-review':
                am = ARGS.search(tx[:3000])
                launches.append({'i': i, 'ts': ts, 'args': am.group('a') if am else ''})
                break
    return {'path': path, 'sid': os.path.basename(path)[:8], 'folder': os.path.basename(os.path.dirname(path)),
            'first_ts': first_ts, 'last_ts': last_ts, 'launches': launches}


def scan(since, until):
    """Main-session transcripts (not subagents) with a pr-review launch and an entry in (since, until]."""
    out = []
    for p in glob.glob(os.path.join(PROJECTS, '*', '*.jsonl')):
        if dt.datetime.fromtimestamp(os.path.getmtime(p), dt.timezone.utc) <= since:
            continue
        s = scan_file(p)
        if not s['launches'] or not s['last_ts'] or T(s['last_ts']) <= since:
            continue
        if T(s['launches'][0]['ts'] or s['first_ts']) > until or start_index(s, since, until) is None:
            continue
        out.append(s)
    out.sort(key=lambda s: s['first_ts'])
    return out


def start_index(s, since, until):
    """First entry to mine: at or after the first pr-review launch, inside (since, until]."""
    li = s['launches'][0]['i']
    for i, d in entries(s['path'], until):
        if i >= li and d.get('timestamp') and T(d['timestamp']) > since:
            return i
    return None


def launch_ts(s, since, until):
    """When this window's review began: the first launch inside the window, else the last launch before it."""
    ts = [la['ts'] for la in s['launches'] if la['ts']]
    inside = [x for x in ts if since < T(x) <= until]
    before = [x for x in ts if T(x) <= since]
    return inside[0] if inside else (before[-1] if before else ts[0])


# ---------------------------------------------------------------- private PRs
def load_private():
    """(repo, number) pairs from every pull URL in PRS, and the bare numbers, whatever else a line holds."""
    priv, nums = set(), set()
    if os.path.exists(PRS_FILE):
        for line in open(PRS_FILE):
            for m in PULL.finditer(line):
                priv.add((m.group(2), m.group(3)))
                nums.add(m.group(3))
    return priv, nums


def pr_of(s, block_text=''):
    """(owner, repo, n) from the launch arguments, else from the first pull URL the session names."""
    for la in s['launches']:
        m = PULL.search(la.get('args') or '')
        if m:
            return m.group(1), m.group(2), m.group(3)
    m = PULL.search(block_text)
    return (m.group(1), m.group(2), m.group(3)) if m else None


def is_private(s, key, private):
    priv, nums = private
    if key and (key[1], key[2]) in priv:
        return True
    # a bare number in the arguments, from any folder, is private if any private PR has that number
    bare = set(re.findall(r'(?:^|[\s#(])(\d{2,6})(?![\w/.-])', ' '.join(la.get('args') or '' for la in s['launches'])))
    return bool(bare & nums)


# ---------------------------------------------------------------- corpus
def wrap(s, w=900):
    out = []
    for para in s.split('\n'):
        while len(para) > w:
            k = para.rfind(' ', 0, w)
            k = k if k > 200 else w
            out.append(para[:k])
            para = para[k:].lstrip()
        out.append(para)
    return '\n'.join(out)


def session_block(s, since, until, private):
    """The session's mined text inside the window, and the counts the corpus control needs."""
    si = start_index(s, since, until)
    if si is None:
        return None, {}
    lines, agent_ids, stats = [], set(), collections.Counter()
    for i, d in entries(s['path'], until):
        if i < si:
            continue
        c = (d.get('message') or {}).get('content')
        ts = (d.get('timestamp') or '')[11:16]
        if d.get('type') == 'assistant' and isinstance(c, list):
            for x in c:
                if x.get('type') == 'text' and x['text'].strip():
                    lines.append(f'[{ts} A] ' + wrap(x['text'].strip()))
                if x.get('type') == 'tool_use' and x['name'] in ('Agent', 'Task'):
                    inp = x.get('input') or {}
                    agent_ids.add(x['id'])
                    lines.append(f"[{ts} AGENT-BRIEF] {inp.get('description', '')}: " + wrap((inp.get('prompt') or '')[:600].strip()))
        if d.get('type') == 'user':
            items = c if isinstance(c, list) else [{'type': 'text', 'text': c or ''}]
            for x in items:
                tx = x.get('text', '') if x.get('type') == 'text' else ''
                if tx.strip().startswith('<task-notification>'):
                    sm = re.search(r'<summary>(.*?)</summary>', tx, re.S)
                    rs = re.search(r'<result>(.*?)(</result>|$)', tx, re.S)
                    st = re.search(r'<status>(.*?)</status>', tx)
                    if rs and sm and sm.group(1).strip().startswith('Agent '):
                        stats['bg_results'] += 1
                    lines.append(f"[{ts} TASK-DONE] {(sm.group(1).strip() if sm else '')} ({st.group(1) if st else ''})"
                                 + ((': ' + wrap(rs.group(1).strip()[:4000])) if rs else ''))
                elif x.get('type') == 'text' and tx.strip() and not d.get('isMeta') and not tx.strip().lower().startswith(SKIP):
                    lines.append(f'[{ts} USER] ' + wrap(tx.strip()[:3000]))
                if x.get('type') == 'tool_result' and x.get('tool_use_id') in agent_ids:
                    r = x.get('content')
                    r = r if isinstance(r, str) else ''.join(y.get('text', '') for y in (r or []) if isinstance(y, dict))
                    if r.strip().startswith(ASYNC_ACK):
                        stats['async_launches'] += 1
                    else:
                        lines.append(f'[{ts} AGENT-REPORT] ' + wrap(r.strip()[:4000]))
    body = '\n'.join(lines)
    key = pr_of(s, body)
    priv = is_private(s, key, private)
    head = (f"=== SESSION {s['sid']} | folder {s['folder'].replace('-Users-' + os.path.basename(HOME), '~')} | PR "
            f"{(key[0] + '/' + key[1] + '#' + key[2]) if key else '(unresolved)'} | {s['first_ts'][:16]} -> {s['last_ts'][:16]} | "
            + ('PRIVATE PR: never name it in your output, call it a private PR' if priv else 'public'))
    return head + '\n' + body + '\n', {'key': key, 'private': priv, **stats}


def corpus_control(tot):
    """Background agents report through task notifications. A corpus holding few of their reports for
    the launches it saw has lost the refuters' verdicts, which once read as 0 refuter results of 401."""
    a, r = tot.get('async_launches', 0), tot.get('bg_results', 0)
    return not (a >= 5 and r < 0.3 * a), f'{a} background agent launches, {r} background reports'


def build_corpus(sessions, since, until, private, out, chunk_chars):
    os.makedirs(out, exist_ok=True)
    blocks, meta, tot = [], [], collections.Counter()
    for s in sessions:
        b, st = session_block(s, since, until, private)
        if b:
            blocks.append(b)
            meta.append({'sid': s['sid'], 'key': st.get('key'), 'private': st.get('private'), 'first_ts': s['first_ts'],
                         'launch_ts': launch_ts(s, since, until), 'folder': s['folder'], 'path': s['path']})
            tot.update({k: v for k, v in st.items() if isinstance(v, int)})
    ok, msg = corpus_control(tot)
    if not ok:
        raise SystemExit('corpus control failed: ' + msg)
    chunks, cur, size = [], [], 0
    for b in blocks:
        if cur and size + len(b) > chunk_chars:
            chunks.append(cur); cur, size = [], 0
        cur.append(b); size += len(b)
    if cur:
        chunks.append(cur)
    for k, c in enumerate(chunks, 1):
        open(os.path.join(out, f'chunk-{k:02d}.txt'), 'w').write('\n'.join(c))
    json.dump(meta, open(os.path.join(out, 'sessions.json'), 'w'), indent=1)
    json.dump({'chunks': len(chunks), 'sessions': len(blocks), **tot}, open(os.path.join(out, 'stats.json'), 'w'))
    return len(chunks), len(blocks), tot


# ---------------------------------------------------------------- measure
def timeline(s, since, until):
    """Seconds from the mined start to the first typed reply, split by what the session waited on."""
    si = start_index(s, since, until)
    seg, prev = collections.Counter(), None
    if si is None:
        return seg
    for i, d in entries(s['path'], until):
        if i < si:
            continue
        ts, t = d.get('timestamp'), d.get('type')
        if not ts or t not in ('assistant', 'user'):
            continue
        now, kind = T(ts), 'A'
        if t == 'user':
            c = (d.get('message') or {}).get('content')
            items = c if isinstance(c, list) else [{'type': 'text', 'text': c or ''}]
            tx = [x.get('text', '') for x in items if x.get('type') == 'text']
            if any(x.get('type') == 'tool_result' for x in items):
                kind = 'TR'
            elif any(x.strip().startswith('<task-notification>') for x in tx):
                kind = 'NOTIF'
            elif typed_text(d):
                kind = 'TYPED'
            else:
                kind = 'OTHER'
        if prev is not None:
            g = (now - prev).total_seconds()
            g = g if 0 <= g <= 12 * 3600 else 0
            if kind == 'TYPED':
                break
            seg[{'A': 'model', 'TR': 'foreground tools', 'NOTIF': 'background agents and tasks',
                 'OTHER': 'other (mostly background waits ended by compaction)'}[kind]] += g
        prev = now
    return seg


def tool_kind(name, inp):
    c = (inp.get('command') or '') if name == 'Bash' else ''
    if name != 'Bash':
        return name
    for k, p in (('gh', r'\bgh\b'), ('mvn', r'\bmvn\b|mvnw'), ('git diff/show/log', r'\bgit (diff|show|log)\b'),
                 ('cat/sed/head/tail', r'\b(cat|sed -n|head|tail)\b'), ('grep', r'\bgrep\b|\brg\b'), ('curl', r'\bcurl\b')):
        if re.search(p, c):
            return 'bash:' + k
    return 'bash:other'


def measure(sessions, since, until, corpus_dir, out):
    seg, per, fill, compactions, outtok = collections.Counter(), [], collections.Counter(), 0, []
    for s in sessions:
        sg = timeline(s, since, until)
        if sg:
            seg.update(sg); per.append(sum(sg.values()) / 60)
        si = start_index(s, since, until)
        if si is None:
            continue
        pend, seen, out_tokens = {}, set(), 0
        for i, d in entries(s['path'], until):
            if i < si:
                continue
            c = (d.get('message') or {}).get('content')
            if d.get('type') == 'assistant':
                mid = (d.get('message') or {}).get('id')
                if mid and mid not in seen:  # one response spans several lines, each repeating its usage
                    seen.add(mid); out_tokens += ((d.get('message') or {}).get('usage') or {}).get('output_tokens') or 0
                for x in c or []:
                    if isinstance(x, dict) and x.get('type') == 'tool_use':
                        pend[x['id']] = tool_kind(x['name'], x.get('input') or {})
            if d.get('type') == 'user':
                items = c if isinstance(c, list) else [{'type': 'text', 'text': c or ''}]
                for x in items:
                    if x.get('type') == 'tool_result' and x.get('tool_use_id') in pend:
                        r = x.get('content')
                        r = r if isinstance(r, str) else ''.join(y.get('text', '') for y in (r or []) if isinstance(y, dict))
                        fill[pend.pop(x['tool_use_id'])] += len(r)
                    if x.get('type') == 'text' and x.get('text', '').strip().lower().startswith('this session is being continued'):
                        compactions += 1
        outtok.append(out_tokens)
    pairs = refuter_pairs(corpus_dir)
    vc, signal = collections.Counter(), 0
    for _, b, r in pairs:
        hit = {k for k, p in VERDICTS if re.search(p, r)}
        vc.update(hit)
        signal += bool(hit & {'REFUTED', 'WEAKENED', 'WRONG'})
    per.sort(); W = sum(seg.values()) or 1; F = sum(fill.values()) or 1
    q = lambda a, f: a[min(len(a) - 1, int(len(a) * f))] if a else 0
    lines = ['# Measurements', '',
             f'- Sessions measured: {len(per)}. Minutes from the mined start to the first typed reply: median {q(per, .5):.0f}, p75 {q(per, .75):.0f}, p90 {q(per, .9):.0f}.',
             '- Where that time went: ' + '; '.join(f'{k} {100 * v / W:.0f}%' for k, v in seg.most_common()) + '.',
             f'- Compactions: {compactions}. Output tokens per session in the window (deduplicated by message id): median {q(sorted(outtok), .5) / 1000:.0f}k.',
             '- Context fill by tool output (characters): ' + '; '.join(f'{k} {100 * v / F:.0f}%' for k, v in fill.most_common(8)) + f'; total {F / 1e6:.0f}M.',
             f'- Refuter-style briefs matched to results: {len(pairs)}; with a refuted, weakened or wrong signal: {signal}. Verdict words: {dict(vc)}.']
    open(out, 'w').write('\n'.join(lines) + '\n')
    return lines


def refuter_pairs(corpus_dir):
    pairs = []
    for fn in sorted(glob.glob(os.path.join(corpus_dir, 'chunk-*.txt'))):
        for sess in open(fn).read().split('=== SESSION ')[1:]:
            sid, briefs = sess[:8], {}
            for e in re.split(r'\n(?=\[\d\d:\d\d [A-Z-]+\])', sess):
                m = re.match(r'\[\d\d:\d\d AGENT-BRIEF\] (.*?): ', e)
                if m:
                    briefs[m.group(1).strip()] = e; continue
                m = re.match(r'\[\d\d:\d\d TASK-DONE\] Agent "(.*?)" (finished|failed|stopped|was stopped)', e)
                if m and m.group(1).strip() in briefs:
                    pairs.append((sid, briefs[m.group(1).strip()], e))
                elif e.startswith('[') and 'AGENT-REPORT]' in e[:23] and briefs:
                    pairs.append((sid, list(briefs.values())[-1], e))
    return [p for p in pairs if REFUTER_BRIEF.search(p[1])]


# ---------------------------------------------------------------- github
class NotFound(Exception):
    pass


class Unprocessable(Exception):  # GitHub's 422: "No commit found for SHA" from commits/<sha>, never a transient
    pass


class Lasting(Exception):  # a refusal kept from an earlier run: a rerun must not fetch it again and stop on a 5xx
    pass


def gh_out(flags, path):
    r = None
    for attempt in range(3):  # this link drops GitHub connections; retry before calling it an error
        try:
            r = subprocess.run(['gh', 'api', *flags, path], capture_output=True, timeout=120)
            r.stdout, r.stderr = (x.decode('utf-8', errors='replace') for x in (r.stdout, r.stderr))
            if r.returncode == 0:
                return r.stdout
        except subprocess.TimeoutExpired:
            r = None
        if r is not None and 'HTTP 404' in r.stderr:
            raise NotFound(path)
        if r is not None and 'HTTP 422' in r.stderr:
            raise Unprocessable(f'{path}: {r.stderr.strip()[:200]}')
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f'gh api {path}: ' + ((r.stderr.strip()[:200]) if r else 'timed out'))


def transient(e):
    """Anything a rerun may clear: a server error, a rate limit (a 429, or a 403 that says so), a timeout, a dropped
    connection ("error connecting to", "connection reset by peer", a TLS handshake), whatever gh prints for it. Only a
    definite refusal (any other 4xx: a 403 on a file too big to serve) lasts."""
    if not isinstance(e, RuntimeError):
        return False
    m = str(e)
    return not re.search(r'HTTP 4\d\d', m) or bool(re.search(r'HTTP 429|rate limit', m, re.I))


def gh_json(path):
    out = gh_out(['--paginate'], path).strip()
    try:
        return json.loads(out)
    except Exception:  # --paginate concatenates JSON arrays as ][
        return json.loads('[' + out.replace('][', ',')[1:-1] + ']') if out.startswith('[') else json.loads(out)


def gh_raw(path):
    """A file's own text: the contents API otherwise wraps it in base64 JSON, and only below 1 MB."""
    return gh_out(['-H', 'Accept: application/vnd.github.raw'], path)


CARRIED = os.path.join(MINE_ROOT, 'carried.json')
# The org-wide `@claude review` Action: SKILL.md is its system prompt. The auditor reads its rules from this file as GitHub
# serves it; on 2026-12-06 it read a checkout here 31 commits behind and reported CI pinned to 0.17.0, unpinned since 10-02.
CI_WORKFLOW = ('openmrs/openmrs-contrib-gha-workflows', '.github/workflows/claude-pr-review.yml')


def caller_pins(body, workflow):
    """The refs a caller's workflow file calls `workflow` at, and the skill_url values passed in those same jobs: a
    skill_url another job passes to another workflow is not this one's."""
    ln = body.split('\n')
    ind = lambda x: len(x) - len(x.lstrip())
    refs, pins = [], []
    for i, x in enumerate(ln):
        m = re.match(r'^[ \t]*(?:-[ \t]*)?uses:[ \t]*[\'"]?' + re.escape(workflow) + r'@([^\s\'"]+)', x)
        if not m:
            continue
        refs.append(m.group(1))
        a = i  # the job's own key: the nearest line above, less indented, that is a bare key
        while a > 0 and not (ind(ln[a - 1]) < ind(x) and re.match(r'^[ \t]*[\w.-]+:[ \t]*(#.*)?$', ln[a - 1])):
            a -= 1
        top = ind(ln[a - 1]) if a > 0 else -1
        b = i + 1
        while b < len(ln) and (not ln[b].strip() or ind(ln[b]) > top):
            b += 1
        job = '\n'.join(ln[a:b])
        pins += [v or w for w, v in re.findall(r'^[ \t]*skill_url:[ \t]*(?:[>|][-+]?[ \t]*\n[ \t]*(\S.*?)|(\S.*?))[ \t]*$', job, re.M)]
        pins += [x.strip() for x in re.findall(r'\{[^}]*\bskill_url:[ \t]*([^,}]+)', job)]  # with: { skill_url: ... }
    return refs, pins


def ci_callers(out):
    """The repositories GitHub's code search finds calling the shared workflow, each with any `skill_url` it passes:
    a caller's own pin overrides the shared default for that repository. Returns the passing failures, which stop the
    stage for a rerun as the workflow's do; a lasting one is written down, and a rerun tries again."""
    p = os.path.join(out, 'gh', 'ci-callers.txt')
    if os.path.exists(p) and not re.search(r'were not checked at|: could not be read \(|search was incomplete', open(p).read()):
        return []
    keep = os.path.exists(p)  # a note: retried, but a passing failure of the retry keeps it
    (wrepo, wpath), now = CI_WORKFLOW, iso(dt.datetime.now(dt.timezone.utc))
    q = f'{os.path.basename(wpath)} in:file org:{wrepo.split("/")[0]} path:.github/workflows'
    hits, total, partial = [], 0, False
    try:
        for page in range(1, 11):  # code search serves 1,000 results at most, 100 a page
            r = json.loads(gh_out([], 'search/code?' + urllib.parse.urlencode({'q': q, 'per_page': 100, 'page': page})))
            hits += r['items']
            total, partial = r.get('total_count') or 0, partial or bool(r.get('incomplete_results'))
            if not r['items'] or len(hits) >= total:
                break
    except Exception as e:
        if transient(e):
            return [] if keep else [f'{wrepo}/{wpath} callers: {e}']
        open(p, 'w').write(f'# the callers of {wrepo}/{wpath} were not checked at {now}: {e}\n')
        return []
    lines = [f'# callers of {wrepo}/{wpath} that code search found at {now}, with the ref each calls it at and any skill_url it'
             ' passes (a ref other than main, or a skill_url, overrides the shared default)'
             + ('; GitHub said the search was incomplete, so a rerun searches again' if partial else '')
             + (f'; it counted {total} files and served {len(hits)}' if len(hits) < total else '')]
    for repo, path in sorted({(h['repository']['full_name'], h['path']) for h in hits if h['repository']['full_name'] != wrepo}):
        try:
            body = gh_raw(f'repos/{repo}/contents/{urllib.parse.quote(path)}')
            refs, pins = caller_pins(body, f'{wrepo}/{wpath}')
            lines.append(f'{repo} {path}: ' + ('calls it @' + ', @'.join(refs) if refs else 'no uses: line naming it') + '; '
                         + (f'skill_url {" ".join(pins)}' if pins else 'no skill_url (the shared default)'))
        except Exception as e:
            if transient(e):
                return [] if keep else [f'{repo} {path}: {e}']
            lines.append(f'{repo} {path}: could not be read ({e})')
    open(p, 'w').write('\n'.join(lines) + '\n')
    return []


def lines_at(out, o, rp, sha, path):
    """`path` as it stood at commit `sha`, one fetch per pair kept under gh/raw/ for a rerun; None where the file was
    not there, and 'gone' where GitHub no longer serves the commit (a force-pushed fork head)."""
    os.makedirs(os.path.join(out, 'gh', 'raw'), exist_ok=True)
    p = os.path.join(out, 'gh', 'raw', f'{rp}__{sha[:12]}__{hashlib.sha1(path.encode()).hexdigest()[:12]}__{os.path.basename(path)[:80]}')
    for mark, said in (('.gone', 'gone'), ('.404', None)):
        if os.path.exists(p + mark):
            return said
    if os.path.exists(p + '.lasting'):
        raise Lasting(open(p + '.lasting').read())
    if not os.path.exists(p):
        try:
            text = gh_raw(f'repos/{o}/{rp}/contents/{urllib.parse.quote(path)}?ref={sha}')
        except NotFound:
            try:
                gh_out([], f'repos/{o}/{rp}/commits/{sha}')  # one page: --paginate on a commit of 300+ files is unparseable
            except (NotFound, Unprocessable):  # an unknown commit answers 422 there, a 404 under contents/
                open(p + '.gone', 'w').close()
                return 'gone'
            open(p + '.404', 'w').close()
            return None
        except Exception as e:
            if transient(e):
                raise
            open(p + '.lasting', 'w').write(str(e)[:200])
            raise Lasting(str(e)[:200])
        open(p, 'w').write(text)
    return open(p).read().split('\n')


def tail_of(hunk, n, side):
    """The end of a diff hunk holding `n` lines of the comment's own side, the other side's lines between them kept: a
    range of -/+ pairs cut to n hunk lines lost its first lines."""
    mine_ = ('-', ' ') if side == 'LEFT' else ('+', ' ')
    out_, k = [], 0
    for x in reversed((hunk or '').split('\n')):
        if k == n:
            break
        out_.append(x)
        k += x[:1] in mine_
    return '\n'.join(reversed(out_))


def file_note(out, key, head, commit, path):
    """Why `path` is not in `head`, by GitHub's compare of `head` and the item's commit (from their merge base, so a
    rebase since `head` leaves it unable to say): (note, kind, paths), where kind is 'renamed' with the old path where
    git called it a rename, or 'possibly' with removed files of the same name, else of the same kind, to be matched
    for their lines (a file renamed and edited, or moved with its line changed, lists as removed plus added), and note
    is what stands where none of them holds the code."""
    plain = f'{path} is not in {head[:12]}, the last head we reviewed before it'
    if not commit:
        return plain, None, []
    p = os.path.join(out, 'gh', f'{key[1]}__compare__{head[:12]}__{commit[:12]}.json')
    if os.path.exists(p + '.lasting'):
        return plain, None, []
    if not os.path.exists(p):
        try:
            got = json.loads(gh_out([], f'repos/{key[0]}/{key[1]}/compare/{head}...{commit}'))
        except Exception as e:
            if transient(e):
                raise
            open(p + '.lasting', 'w').write(str(e)[:200])
            return plain, None, []
        json.dump({'merge_base': (got.get('merge_base_commit') or {}).get('sha'), 'files': got.get('files', [])}, open(p, 'w'))
    data = json.load(open(p))
    files, rebased = data['files'], bool(data.get('merge_base')) and data['merge_base'] != head
    me = [f for f in files if f.get('filename') == path]
    if me and me[0].get('status') == 'renamed' and me[0].get('previous_filename'):
        return plain, 'renamed', [me[0]['previous_filename']]
    if me and me[0].get('status') == 'added':
        gone = [f['filename'] for f in files if f.get('status') == 'removed' and os.path.splitext(f['filename'])[1] == os.path.splitext(path)[1]]
        same = [g for g in gone if os.path.basename(g) == os.path.basename(path)]
        note = (f"{path} was added after {head[:12]}, the last head we reviewed before it (GitHub's compare)" if not rebased else
                f"{plain}; the branch was rebased since, so GitHub's compare, which starts from the merge base, cannot say whether it was added after it")
        return note, 'possibly', (same or gone)[:3]
    return plain, None, []

KEYWORDS = {'return', 'null', 'true', 'false', 'else', 'break', 'continue', 'this', 'super', 'final', 'static', 'void', 'public',
            'private', 'protected', 'throw', 'throws', 'catch', 'finally', 'default', 'case', 'switch', 'while', 'none', 'self',
            'undefined', 'function', 'const', 'async', 'await', 'yield', 'pass', 'begin', 'end', 'done', 'then', 'elif', 'fi',
            'class', 'interface', 'enum', 'import', 'package', 'extends', 'implements', 'abstract', 'override', 'string', 'list'}
generic = lambda x: not [w for w in re.findall(r'[A-Za-z_]\w{3,}', x) if w.lower() not in KEYWORDS]  # `}`, `return null;`, `*/`


def match(head, have, want, line):
    """The window of `have` that best matches the lines an item was raised on, and, where the line it was raised on
    matches better somewhere outside that window, a second window there: lines an author added above an unchanged
    line can match a lookalike elsewhere and carry the block away from it."""
    # 1.0 only for the same line: the compare is cut at 200 characters (quadratic: 500 took minutes a head on a megabyte)
    rat = lambda a, b: 1.0 if a == b.strip() else min(0.99, difflib.SequenceMatcher(None, a[:200], b.strip()[:200], autojunk=False).ratio())
    near = lambda j: -abs(j + 1 - line) if isinstance(line, int) else 0  # a tie goes to the place the comment names
    window = lambda j, k=1: '\n'.join(f'{n + 1}: {have[n][:300]}' for n in range(max(0, j - max(5, k + 1)), min(len(have), j + 6)))
    score = [sum(rat(w, have[j - len(want) + 1 + k]) if j - len(want) + 1 + k >= 0 else 0 for k, w in enumerate(want)) / len(want)
             for j in range(len(have))]
    # where the line it was raised on stands unchanged, centre on it: a line or two added above it shift the block's
    # alignment past it (0.71, centred one line off); among several copies (`return null;`), the block and the place
    # the comment names decide
    # a generic line (`}`, `return null;`) stands only where the distinctive lines before it do too: some copy of it is
    # always there, and a class header with a brace scored a method added later past 0.6
    ctx = [(k, w) for k, w in enumerate(want[:-1]) if w and not generic(w)]

    def stands(j):
        if not (want[-1] and have[j].strip() == want[-1]):
            return False
        if not generic(want[-1]):
            return True
        b = j - len(want) + 1
        return all(b + k >= 0 and rat(w, have[b + k]) >= 0.8 for k, w in ctx) if ctx else score[j] >= 0.999
    exact = [j for j in range(len(have)) if stands(j)]
    i = max(exact or range(len(have)), key=lambda j: (score[j], near(j)))
    floor = lambda x: int(x * 100) / 100  # rounded, a one-character change read 1.0
    got = {'head': head[:12], 'best_match': floor(score[i]), 'lines': window(i, len(want)),
           '_range': (max(0, i - max(5, len(want) + 1)), min(len(have), i + 6)),
           'line_identical': stands(i)}
    if want[-1]:
        own = [rat(want[-1], x) for x in have]
        j = max(range(len(have)), key=lambda j: (own[j], near(j)))
        if abs(j - i) > 5 and own[j] > own[i] and own[j] >= 0.75:  # below that it is noise: #85's job flags met `.entrySet()) {` at 0.45
            got['the_line_itself'] = {'best_match': floor(own[j]), 'lines': window(j), 'line_identical': stands(j)}
    return got


def match_deleted(head, have, ctx, dels, line=None):
    """A comment on a deleted line: its place is where the unchanged lines before the deletion stand, and the deletion
    stands at our head only if its lines follow them there. A copy of the same guard in another method is not that
    place, and matched as a block it carried the window there."""
    rat = lambda a, b: 1.0 if a == b.strip() else min(0.99, difflib.SequenceMatcher(None, a[:200], b.strip()[:200], autojunk=False).ratio())
    score = [sum(rat(w, have[j - len(ctx) + 1 + k]) if j - len(ctx) + 1 + k >= 0 else 0 for k, w in enumerate(ctx)) / len(ctx)
             for j in range(len(have))]
    near = lambda j: -abs(j + 1 - line) if isinstance(line, int) else 0
    j = max(range(len(have)), key=lambda j: (score[j], near(j)))
    after = [x.strip() for x in have[j + 1:j + 3 + len(dels)]]
    mine_ = [d for d in dels if not generic(d)]  # a deleted `}` stands somewhere in any file
    end = j + len(dels)
    return {'head': head[:12], 'best_match': int(score[j] * 100) / 100,
            'lines': '\n'.join(f'{n + 1}: {have[n][:300]}' for n in range(max(0, end - max(5, len(ctx) + len(dels) + 1)), min(len(have), end + 6))),
            'line_identical': end < len(have) and have[end].strip() == dels[-1], 'base_side': True,
            'deleted_lines_stand': bool(mine_) and all(d in after for d in mine_)}


def at_our_head(out, key, base, ours_rv, item_when, commit, path, hunk, side, line=None, span=1):
    """Where an item stands against our reviews: on a head one of them reviewed; for an inline comment, the same file's
    lines at a head we reviewed before it, one that shows what it points at where any does, else the best match; for a review body, the base branch's commits since our
    last review before it. So
    the judges can tell a miss from code no review of ours saw: on 2026-12-06, 4 of their 10 misses were lines a later
    commit brought in (#85's job flags, #77's null date) or merges that broke after the base moved (#86, #57)."""
    before = [(t, h) for t, h in ours_rv if T(t) < T(item_when)]  # a head reviewed only after it saw the item itself
    if not before:
        return 'no review of ours before it'
    when, head = before[-1]
    if not path:  # a review body can be about the merge result, which the base changes under an unchanged head (#57)
        return {'raised_on': (commit or '?')[:12], 'our_last_head_before_it': head[:12],
                'on_a_head_we_reviewed': bool(commit) and commit in {h for _, h in before},
                'base_commits_between': base_moves(out, key, base, when, item_when) if base else 'base branch unknown'}
    if commit and commit in {h for _, h in before}:
        return 'on a head we reviewed'
    # the line it was raised on and up to five before it, blank ones included as the file keeps them: one line alone
    # (#85's "Boolean.FALSE)) {") matched elsewhere, and three generic ones (`}`, `}`, `return null;`) tie across methods
    deleted = side == 'LEFT' and (hunk or '').rstrip('\n').split('\n')[-1][:1] == '-'
    hl = [x for x in (hunk or '').split('\n') if x[:1] in ('+', '-', ' ')]
    k_ = len(hl)
    while deleted and k_ and hl[k_ - 1][:1] == '-':
        k_ -= 1
    dels = [x[1:].strip() for x in hl[k_:]][-min(40, max(6, span)):] if deleted else []
    ctx_d = [x[1:].strip() for x in hl[:k_] if x[:1] == ' ' and x[1:].strip()][-6:] if deleted else []
    if not [x for x in ctx_d if not generic(x)]:  # `}`, `}`, `@Override` before a deleted method place nothing
        ctx_d = []
    want = [x[1:].strip() for x in (hunk or '').split('\n') if x[:1] in (('-', ' ') if deleted else ('+', ' '))][-min(40, max(6, span)):]
    if not any(want):  # stockmanagement #57's unused-import comment came with an empty hunk
        return (f'GitHub gave no lines for it; our last review before it was of {head[:12]}' if not (hunk or '').strip()
                else f'our last review before it was of {head[:12]}; the lines it was raised on are blank')
    best, first, shows = None, None, False  # every head we reviewed before it, newest review first: a later review can name an older commit
    gone_ = {d for d in dels if not generic(d)}  # a deleted `}` stands somewhere in any file
    for h in dict.fromkeys(h for _, h in reversed(before)):
        try:
            have = lines_at(out, key[0], key[1], h, path)
        except Exception as e:
            if transient(e):  # a rerun may clear it: stop the stage rather than file a gap
                raise
            have = f'{path} at {h[:12]}, a head we reviewed before it, could not be read ({str(e)[:160]})'
        if isinstance(have, list):
            m = match_deleted(h, have, ctx_d, dels, line) if ctx_d else match(h, have, want, line)
            m['_have'] = have
            # a head that shows what it points at wins over one whose block only scores higher: its line unchanged, or for
            # a deleted line, the deleted lines gone from the whole file (a guard moved elsewhere is no deletion). A line
            # added above it since scored the head that held it 0.51, against 0.96 for an older head without it
            s_ = (bool(gone_) and not gone_ & {x.strip() for x in have}) if deleted else m['line_identical']
            if best is None or (s_, m['best_match']) > (shows, best['best_match']):
                best, shows = m, s_
        elif first is None:
            first = (h, have)
    if best is not None:  # on the base's side, deleted lines standing at our head mean the deletion came after it
        have_, rng = best.pop('_have'), best.pop('_range', None)
        if not deleted or ctx_d:
            return best
        gone_lines = [x[1:].strip() for x in (hunk or '').split('\n') if x[:1] == '-'][-min(40, max(6, span)):]
        mine_ = [x for x in gone_lines if not generic(x)]  # a deleted `}` stands somewhere in any file
        here = {x.strip() for x in have_[rng[0]:rng[1]]}  # the file's lines, not the display cut to 300 characters
        return {**best, 'base_side': True, 'deleted_lines_stand': bool(mine_) and all(x in here for x in mine_)}
    h, have = first
    if have == 'gone':
        return f'{h[:12]}, the last head we reviewed before it, is no longer served by GitHub'
    if have is not None:
        return have
    note, kind, moved = file_note(out, key, h, commit, path)
    if moved:  # git's rename is the file's old path; a removed file of the same name or kind only possibly is (a module's pom.xml)
        found = None
        for mv in moved:
            try:
                old = lines_at(out, key[0], key[1], h, mv)
            except Exception as e:
                if transient(e):
                    raise
                old = None
            if isinstance(old, list):
                m = match(h, old, want, None)
                if found is None or m['best_match'] > found[0]['best_match']:
                    found = (m, mv)
        if found and (kind == 'renamed' or found[0]['best_match'] >= 0.6):  # an unrelated removed file of the same kind is no move
            found[0].pop('_range', None)
            return {**found[0], ('moved_from' if kind == 'renamed' else 'possibly_moved_from'): found[1]}
        if kind == 'renamed':
            return f'{path} was renamed from {moved[0]} after {h[:12]}, the last head we reviewed before it, and {moved[0]} is not there either'
    return note


def base_moves(out, key, base, last, end):
    """Commits that landed on the PR's base branch between our review at `last` and `end`, kept for a rerun: a merge
    result that broke only after the base moved is no miss of that review."""
    p = os.path.join(out, 'gh', '__'.join(key) + f'.base-{T(last):%Y%m%dT%H%M%S}-{T(end):%Y%m%dT%H%M%S}.json')
    if os.path.exists(p + '.404'):
        return f'base branch {base} not found'
    if os.path.exists(p + '.lasting'):
        return f'the commits on base branch {base} could not be read ({open(p + ".lasting").read()})'
    if not os.path.exists(p):
        q = urllib.parse.urlencode({'sha': base, 'since': last, 'until': end, 'per_page': 100})
        try:
            cs = gh_json(f'repos/{key[0]}/{key[1]}/commits?{q}')
        except (NotFound, Unprocessable):
            open(p + '.404', 'w').close()
            return f'base branch {base} not found'
        except Exception as e:
            if transient(e):
                raise
            open(p + '.lasting', 'w').write(str(e)[:160])
            return f'the commits on base branch {base} could not be read ({str(e)[:160]})'
        json.dump(cs, open(p, 'w'))
    cs = sorted(json.load(open(p)), key=lambda c: c['commit']['committer']['date'])
    return {'count': len(cs), 'first': [{'when': c['commit']['committer']['date'], 'sha': c['sha'][:10],
                                         'subject': c['commit']['message'].split('\n')[0][:100]} for c in cs[:15]]}


def github(meta, since, until, out):
    """Fetch each reviewed PR, then write github.md and the judges' batches. Returns (login, the number of PRs
    for the judges, errors); with errors, no batches are written and the agents wait for a rerun."""
    os.makedirs(os.path.join(out, 'gh'), exist_ok=True)
    try:
        r = subprocess.run(['gh', 'api', 'user', '--jq', '.login'], capture_output=True, text=True, timeout=60)
    except (subprocess.TimeoutExpired, OSError) as e:
        raise SystemExit(f'github stage: `gh api user` failed ({type(e).__name__})')
    login = r.stdout.strip()
    if r.returncode != 0 or not login:
        raise SystemExit('github stage: `gh api user` gave no login, so the owner\'s comments could not be told from others\'')
    first = {}
    for m in meta:
        if m['key']:
            k = tuple(m['key'])
            if k not in first or T(m['launch_ts']) < T(first[k]):
                first[k] = m['launch_ts']
    # PRs an earlier run reviewed and saw open: their maintainers' comments made in this window are judged here
    carried = {tuple(k.split('/')): v for k, v in (json.load(open(CARRIED)) if os.path.exists(CARRIED) else {}).items()}
    for k, v in carried.items():
        if k not in first or T(v) < T(first[k]):
            first[k] = v
    errors, unreachable = [], []
    for key in first:
        p = os.path.join(out, 'gh', '__'.join(key) + '.json')
        if os.path.exists(p):
            continue
        o, rp, n = key
        try:
            res = {name: gh_json(path) for name, path in (
                ('pr', f'repos/{o}/{rp}/pulls/{n}'), ('reviews', f'repos/{o}/{rp}/pulls/{n}/reviews?per_page=100'),
                ('comments', f'repos/{o}/{rp}/pulls/{n}/comments?per_page=100'),
                ('issue_comments', f'repos/{o}/{rp}/issues/{n}/comments?per_page=100'))}
            json.dump(res, open(p, 'w'))
        except NotFound:
            unreachable.append('/'.join(key))
        except Exception as e:
            errors.append(f'{"/".join(key)}: {e}')
    wf = os.path.join(out, 'gh', 'ci-workflow.yml')
    had = os.path.exists(wf)  # a note: its cause may be gone, but a passing failure of the retry keeps it
    if not had or ' as GitHub served it at ' not in open(wf).readline():  # the auditor's copy of the Action's rules
        (wrepo, wpath), now = CI_WORKFLOW, iso(dt.datetime.now(dt.timezone.utc))
        try:  # fetched before the file is opened: a failure must leave no file, or the rerun skips the fetch
            text = f'# {wrepo}/{wpath} as GitHub served it at {now}\n' + gh_raw(f'repos/{wrepo}/contents/{wpath}')
        except NotFound:
            text = f'# {wrepo}/{wpath} answered 404 at {now}, so the Action\'s workflow could not be read\n'
        except Exception as e:
            text = None if transient(e) else f'# {wrepo}/{wpath} could not be read at {now}: {str(e)[:200]}\n'
            if text is None and not had:
                errors.append(f'{wrepo}/{wpath}: {e}')
        if text is not None:
            open(wf, 'w').write(text)

    errors += ci_callers(out)

    def incomplete():
        open(os.path.join(out, 'github.md'), 'w').write('# GitHub outcomes\n\nIncomplete; rerun to fetch:\n' + ''.join(f'- {e}\n' for e in errors))
        return login, 0, errors
    if errors:
        return incomplete()
    bot = lambda u: (u or {}).get('type') == 'Bot' or (u or {}).get('login', '').endswith('[bot]')
    after = lambda a, b: bool(a) and T(a) > T(b)
    inside = lambda a, lo: after(a, lo) and not after(a, iso(until))  # each comment is judged in one window only
    still_open, not_seen = {}, 0
    dist, longs, react, closed, batches = collections.Counter(), [], collections.Counter(), [], []
    for key, ts0 in first.items():
        gp = os.path.join(out, 'gh', '__'.join(key) + '.json')
        if not os.path.exists(gp):
            continue
        d = json.load(open(gp))
        lo = max(ts0, iso(since), key=T)  # judged here: after the first review, and inside this window
        cm = d['comments']; kids = collections.defaultdict(list)
        for c in cm:
            if c.get('in_reply_to_id'):
                kids[c['in_reply_to_id']].append(c)
        ours = [c for c in cm + d['issue_comments'] if c['user']['login'] == login and inside(c['created_at'], iso(since))]
        for c in ours:
            for k in ('+1', '-1', 'laugh', 'confused', 'heart', 'hooray', 'rocket', 'eyes'):
                react[k] += (c.get('reactions') or {}).get(k, 0)
        for c in cm:
            if c.get('in_reply_to_id') or c['user']['login'] != login or not inside(c['created_at'], iso(since)):
                continue
            th = [c] + sorted(kids.get(c['id'], []), key=lambda x: x['created_at'])
            dist[min(len(th), 6)] += 1
            if len(th) >= 4:
                longs.append('/'.join(key) + f" {c['path']}: " + ' | '.join(f"{x['user']['login']}: {x['body'][:140]}" for x in th[:3]).replace('\n', ' '))
        pr = d['pr']
        if pr.get('state') == 'open' or (pr.get('closed_at') and T(pr['closed_at']) > until):  # open at the window's end
            still_open['/'.join(key)] = ts0
        if pr.get('state') == 'closed' and not pr.get('merged_at') and ours:
            closed.append('/'.join(key) + ' — ' + ' | '.join(f"{x['user']['login']}: {x['body'][:160]}" for x in d['issue_comments'][-2:]).replace('\n', ' '))
        shown = {rv['id']: rv['submitted_at'] for rv in d['reviews'] if rv.get('id') is not None and rv.get('submitted_at')}
        # a review's comments are dated when drafted and seen when it is submitted; none is seen before it was made
        seen_at = lambda c: max([c['created_at']] + ([shown[c['pull_request_review_id']]] if c.get('pull_request_review_id') in shown else []), key=T)
        theirs = []
        for c in cm:
            if c.get('in_reply_to_id') or bot(c['user']) or c['user']['login'] in (login, pr['user']['login']) or not inside(seen_at(c), lo):
                continue
            end_ = c.get('line') or c.get('original_line'); start_ = c.get('start_line') or c.get('original_start_line')
            cross = bool(c.get('start_side')) and c.get('start_side') != c.get('side')  # the two panes number lines apart
            span = (end_ - start_ + 1) if isinstance(start_, int) and isinstance(end_, int) and end_ >= start_ and not cross else 1
            theirs.append({'who': c['user']['login'], 'when': seen_at(c),
                           'where': (f"{c['path']}:{start_}-{end_}" if span > 1 else
                                     f"{c['path']}:{c.get('start_side', '')[:1]}{start_}-{c.get('side', '')[:1]}{end_}" if cross else f"{c['path']}:{end_}"),
                           'on_commit': (c.get('original_commit_id') or '')[:12],
                           'raised_on_lines': tail_of(c.get('diff_hunk'), min(40, max(6, span)), c.get('side')),
                           'body': c['body'][:1500], 'thread': [{'who': x['user']['login'], 'body': x['body'][:600]} for x in kids.get(c['id'], [])],
                           '_src': (c.get('original_commit_id'), c.get('path'), c.get('diff_hunk'), c.get('side'),
                                    c.get('original_line') or c.get('line'), span)})
        for rv in d['reviews']:
            if rv.get('state') == 'CHANGES_REQUESTED' and not bot(rv['user']) and rv['user']['login'] != login and inside(rv.get('submitted_at'), lo):
                theirs.append({'who': rv['user']['login'], 'when': rv['submitted_at'], 'where': 'review body', 'on_commit': (rv.get('commit_id') or '')[:12],
                               'body': (rv.get('body') or '')[:1500], 'thread': [], '_src': (rv.get('commit_id'), None, None, None, None, 1)})
        by_review = collections.defaultdict(list)
        for c in cm:
            by_review[c.get('pull_request_review_id')].append(c)
        reply_only = lambda rv: (rv.get('id') is not None and rv.get('state') == 'COMMENTED' and not (rv.get('body') or '').strip()
                                 and bool(by_review.get(rv.get('id'))) and all(c.get('in_reply_to_id') for c in by_review[rv.get('id')]))
        ours_rv = sorted(((rv['submitted_at'], rv['commit_id']) for rv in d['reviews'] if (rv.get('user') or {}).get('login') == login
                          and rv.get('submitted_at') and rv.get('commit_id') and not reply_only(rv)), key=lambda r: r[0])
        try:
            for it in theirs:
                it['code_at_our_last_head'] = at_our_head(out, key, (pr.get('base') or {}).get('ref'), ours_rv, it['when'], *it.pop('_src'))
        except Exception as e:  # a passing fetch failure, or anything unforeseen: rerun, rather than file a gap
            errors.append(f'{"/".join(key)}: {e}')
            continue
        not_seen += sum(not (c == 'on a head we reviewed' or isinstance(c, dict) and c.get('on_a_head_we_reviewed'))
                        for c in (it['code_at_our_last_head'] for it in theirs))
        if theirs:
            posted = [{'when': seen_at(c), 'where': c.get('path', 'conversation') + (f":{c.get('line')}" if c.get('line') else ''),
                       'reply': bool(c.get('in_reply_to_id')), 'body': c['body'][:1200]} for c in cm + d['issue_comments'] if c['user']['login'] == login]
            posted += [{'when': rv.get('submitted_at'), 'where': 'review body', 'reply': False, 'body': rv['body'][:1200]}
                       for rv in d['reviews'] if rv['user']['login'] == login and (rv.get('body') or '').strip()]
            batches.append({'pr': f'https://github.com/{"/".join(key[:2])}/pull/{key[2]}', 'title': pr.get('title'), 'author': pr['user']['login'],
                            'our_first_review_session': ts0, 'merged': bool(pr.get('merged_at')), 'state': pr.get('state'),
                            'our_reviews': [{'when': t, 'head': h[:12]} for t, h in ours_rv],
                            'our_posted_comments': sorted(posted, key=lambda x: x['when'] or ''), 'their_comments_after_our_first_review': theirs})
    if errors:
        return incomplete()
    json.dump(still_open, open(os.path.join(out, 'carried-next.json'), 'w'), indent=1)
    os.makedirs(os.path.join(out, 'outcomes'), exist_ok=True)
    for k in range(0, len(batches), 18):
        json.dump(batches[k:k + 18], open(os.path.join(out, 'outcomes', f'batch-{k // 18 + 1:02d}.json'), 'w'), indent=1)
    tot = sum(dist.values())
    lines = ['# GitHub outcomes', '', f'- Account: {login}. PRs: {len(first)}.',
             f"- Our top-level inline comments in the window: {tot}; thread length (messages): {dict(sorted(dist.items()))}.",
             f'- Reactions on our comments in the window: {dict(react)}.',
             f"- PRs with other reviewers' later comments, for the judges: {len(batches)}. The judges see top-level inline comments and "
             "changes-requested reviews only; a point raised in a commented review's body or the conversation is not judged.",
             f'- Of their items, raised on a head none of our earlier reviews covered: {not_seen}; each says where it stands for the judges.',
             '', '## Threads of four or more messages'] + ['- ' + x for x in longs] + ['', '## Closed unmerged after our comments'] + ['- ' + x for x in closed] + \
            ['', '## Unreachable (404), skipped'] + ['- ' + x for x in unreachable]
    open(os.path.join(out, 'github.md'), 'w').write('\n'.join(lines) + '\n')
    return login, len(batches), []


# ---------------------------------------------------------------- memories
def memories(since, until, out_dir, chunk_chars=350000):
    """Memories changed inside the window that carry a review or a tooling lesson, in chunks one reader can read in
    full. A file name's _ and - read as spaces, so feedback_wait_loops_... matches 'wait loops'."""
    files = []
    for p in sorted(glob.glob(os.path.join(PROJECTS, '*', 'memory', '*.md'))):
        b = os.path.basename(p)
        mt = dt.datetime.fromtimestamp(os.path.getmtime(p), dt.timezone.utc)
        if b == 'MEMORY.md' or not (since < mt <= until):
            continue
        t = open(p, errors='replace').read()
        desc = (re.search(r'description:\s*"?(.*?)"?\n', t[:1200]) or [None, ''])[1]
        words = re.sub(r'[_-]', ' ', b) + ' ' + desc
        if REVIEWISH.search(words) or TOOLISH.search(words):
            files.append(f'\n##### FILE {os.path.basename(os.path.dirname(os.path.dirname(p)))}/{b}\n' + t)
    chunks, cur = [], []
    for f in files:
        if cur and sum(map(len, cur)) + len(f) > chunk_chars:
            chunks.append(cur); cur = []
        cur.append(f)
    if cur:
        chunks.append(cur)
    os.makedirs(out_dir, exist_ok=True)
    for k, c in enumerate(chunks, 1):
        open(os.path.join(out_dir, f'memories-{k:02d}.txt'), 'w').write(''.join(c))
    return len(files), len(chunks)


def memory_scope(mem_from, since, until):
    """The briefs' words for which memories the readers got: a brief saying "changed since the last run" called a
    backfill's older files new."""
    day = lambda t: iso(t)[:10]
    if mem_from == since:
        return f"changed during this run's window, {day(since)} to {day(until)}"
    return f'changed between {day(mem_from)} and {day(until)}' + (
        f" (a one-time backfill reaching back before this run's window, {day(since)} to {day(until)})" if mem_from < since else '')


# ---------------------------------------------------------------- challenges
def challenges(since, until, path):
    """Every owner challenge to a pick inside the window, from every session the owner typed in, each with the reply's
    opening. Replays (/private/tmp folders), blind runs (~/.claude/blind-runs), pipeline sessions (~/.claude/pipeline) and
    this script's own agents (~/.claude/pr-review-mining) are skipped: their prompts are briefs, not the owner, and the
    machinery brief quotes "are you sure". A PR link is masked: this file goes to agents."""
    rows = []
    for p in glob.glob(os.path.join(PROJECTS, '*', '*.jsonl')):
        folder = os.path.basename(os.path.dirname(p))
        if folder.startswith('-private-') or any(x in folder for x in ('-claude-blind-runs-', '-claude-pipeline-', '-claude-pr-review-mining-')):
            continue
        typed, pending = 0, None
        for _, d in entries(p, until):
            t = typed_text(d)
            if t is not None:
                if pending:
                    rows.append(pending + ['(no reply text)'])
                pending = None
                if d.get('timestamp') and T(d['timestamp']) > since and CHALLENGE.search(t):
                    pending = [d['timestamp'][:16], os.path.basename(p)[:8], typed > 0, PULL.sub('a PR', t)[:200]]
                typed += 1
            elif pending and d.get('type') == 'assistant':
                a = ' '.join(x.strip() for x in texts((d.get('message') or {}).get('content')) if x.strip())
                if a:
                    rows.append(pending + [PULL.sub('a PR', a)[:240]])
                    pending = None
        if pending:
            rows.append(pending + ['(no reply text)'])
    rows.sort()
    after = sum(1 for r in rows if r[2])
    lines = [f'# Owner challenges to a pick, {iso(since)} to {iso(until)}', '',
             f'{len(rows)} challenges; {after} came after a pick or claim in the same session, the rest opened one.',
             "A reply conceding the pick was never proven is a pick presented before proposing-fixes.md's steps 4 and 5.", '']
    lines += [f'- {ts} {sid}{"" if prior else " (opened the session)"}: "{q}" -> "{a}"' for ts, sid, prior, q, a in rows]
    open(path, 'w').write('\n'.join(lines) + '\n')
    return len(rows), after


# ---------------------------------------------------------------- headless agents
def final_text(jsonl):
    """The agent's report. A Stop hook can draw replies after it: a short one amends the report and is
    appended; one at least half its length is a rewrite and replaces it."""
    texts_, res = [], {}
    for line in open(jsonl):
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get('type') == 'assistant' and not d.get('parent_tool_use_id'):
            texts_ += [c['text'] for c in (d['message'].get('content') or []) if c.get('type') == 'text' and c['text'].strip()]
        if d.get('type') == 'result':
            res = d
    if not texts_:
        return res.get('result', '') or '', res
    longest, last = max(texts_, key=len), texts_[-1]
    if last is longest or len(last) >= len(longest) / 2:
        return last, res
    return longest + '\n\n## Amendment (after the Stop hook)\n' + last, res


def run_agent(d, brief, model, allow=None):
    """Run one headless agent in folder d with read-only tools. Skips a finished run. Its brief and logs go to
    d + '.log', outside its folder: agents given them beside their inputs spent calls reading their own stream."""
    rep = os.path.join(d, 'report.md')
    if os.path.exists(rep) and os.path.getsize(rep) > 200:
        return d, 'cached', 0.0
    log = d + '.log'
    os.makedirs(log, exist_ok=True)
    open(os.path.join(log, 'BRIEF.md'), 'w').write(brief)
    cmd = ['claude', '-p', brief, '--output-format', 'stream-json', '--verbose', '--strict-mcp-config',
           '--allowedTools', *(allow or READ_ONLY), '--disallowedTools', *DENY] + (['--model', model] if model else [])
    try:
        with open(os.path.join(log, 'out.jsonl'), 'w') as o, open(os.path.join(log, 'err.txt'), 'w') as e:
            rc = subprocess.run(cmd, cwd=d, stdin=subprocess.DEVNULL, stdout=o, stderr=e, timeout=4 * 3600).returncode
    except subprocess.TimeoutExpired:
        return d, 'timeout', 0.0
    body, res = final_text(os.path.join(log, 'out.jsonl'))
    cost = res.get('total_cost_usd') or 0.0
    status = res.get('subtype') or f'exit {rc}'
    if res.get('is_error'):
        status = 'error: ' + str(res.get('result') or '')[:80]
    if rc == 0 and status == 'success' and len(body) > 200:
        open(rep, 'w').write(body + f"\n\n<!-- cost=${cost:.2f} session {res.get('session_id')} -->\n")
    elif status == 'success':
        status = 'no report'
    return d, status, cost


def stage(d, files):
    os.makedirs(d, exist_ok=True)
    for name, src in files.items():
        dst = os.path.join(d, name)
        if isinstance(src, str) and src and os.path.exists(src):
            shutil.copy(src, dst)
        elif isinstance(src, str):
            open(dst, 'w').write(src)
    return d


def fill(name, **kv):
    t = open(os.path.join(BRIEFS, name)).read()
    for k, v in kv.items():
        t = t.replace('@@' + k + '@@', str(v))
    left = re.findall(r'@@\w+@@', t)
    if left:
        raise SystemExit(f'brief {name}: unfilled {left}')
    return t


def split_catalog(t):
    parts = re.split(r'(?m)^(#{1,2} \d+\.[^\n]*)\n', t)
    if len(parts) < 3:
        return t, t
    head, secs = parts[0], [(parts[i], parts[i + 1]) for i in range(1, len(parts), 2)]
    num = lambda h: int(re.match(r'#{1,2} (\d+)', h).group(1))
    return (head + ''.join(h + '\n' + b for h, b in secs if num(h) in (1, 2, 5)),
            head[:1500] + ''.join(h + '\n' + b for h, b in secs if num(h) in (3, 4)))


def ledger_extracts(dst):
    """Parked and killed pr-review items from the ledger, each with context from its own section only."""
    path = os.path.join(LESSONS, 'REJECTED.md')
    L = open(path).read().split('\n') if os.path.exists(path) else []
    part = [0] * len(L)  # each line's section
    for i in range(1, len(L)):
        part[i] = part[i - 1] + L[i].startswith('## ')
    named = {part[i] for i, l in enumerate(L) if 'pr-review' in l}  # sections whose heading or body names pr-review
    span = lambda a, b, i: ' '.join(L[k].strip() for k in range(max(0, a), min(b, len(L))) if part[k] == part[i])
    parked, killed, sec, under = [], [], '', False
    for i, l in enumerate(L):
        if l.startswith('## '):
            sec = l[3:]
        rel = 'pr-review' in sec or ('owner-directed' in sec and part[i] in named) or 'pr-review' in span(i - 6, i + 1, i)
        if rel and 'REOPEN ON' in l:
            j = i
            while j > 0 and not re.match(r'\s*(- )?\*\*', L[j]) and i - j < 12:
                j -= 1
            parked.append(f'[{i + 1}] ({sec[:60]}) ' + span(j, i + 2, i)[:420])
        if l.startswith('**') or l.startswith('## '):
            under = bool(re.match(r'(?i)\*\*(rejected|declined|killed|checked, no change|left out)', l))
        if rel and (re.search(r'(?i)\*\*killed|killed by gate|\b(killed|declined|rejected)\b', l) or (under and l.lstrip().startswith('- '))):
            killed.append(f'[{i + 1}] ({sec[:60]}) ' + span(i, i + 6, i)[:600])
    open(os.path.join(dst, 'parked.txt'), 'w').write('\n\n'.join(parked) + '\n')
    open(os.path.join(dst, 'killed.md'), 'w').write('\n\n'.join(killed) + '\n')


def agents(out, args, n_chunks, sessions_n, window, login, n_mem, since, until, mem_scope):
    common = {'SKILL.md': os.path.join(SKILLS, 'pr-review', 'SKILL.md'), 'posting.md': os.path.join(SKILLS, 'pr-review', 'posting.md'),
              'PRS-private.txt': PRS_FILE if os.path.exists(PRS_FILE) else ''}
    version = (re.search(r'^version:\s*(\S+)', open(common['SKILL.md']).read(), re.M) or [None, '?'])[1]
    costs, fails = [], []

    def go(jobs):
        with cf.ThreadPoolExecutor(args.parallel) as ex:
            for d, status, cost in ex.map(lambda j: run_agent(j[0], j[1], args.model, j[2] if len(j) > 2 else None), jobs):
                costs.append(cost)
                if status not in ('success', 'cached'):
                    fails.append(f'{os.path.relpath(d, out)}: {status}')

    # 1. readers, outcomes judges, memory readers, auditor
    jobs = []
    for k in range(1, n_chunks + 1):
        ch = os.path.join(out, 'corpus', f'chunk-{k:02d}.txt'); txt = open(ch).read()
        heads = re.findall(r'^=== SESSION .*?\| (\d{4}-\d\d-\d\dT[\d:]{5}) ->', txt, re.M)
        d = stage(os.path.join(out, 'readers', f'r{k:02d}'), {**common, 'chunk.txt': ch})
        jobs.append((d, fill('reader.md', N_READERS=n_chunks, SESSIONS_N=len(heads), VERSION=version,
                                 DATE_RANGE=f'{heads[0][:10]} to {heads[-1][:10]}' if heads else window)))
    for b in sorted(glob.glob(os.path.join(out, 'outcomes', 'batch-*.json'))):
        d = stage(os.path.join(out, 'judges', os.path.basename(b)[:-5]), {'batch.json': b, 'PRS-private.txt': common['PRS-private.txt']})
        jobs.append((d, fill('outcomes.md', LOGIN=login)))
    recipes = os.path.join(HOME, '.claude', 'pr-review-recipes.md')
    recipes = recipes if os.path.exists(recipes) else '(no recipes file yet)\n'  # the memory readers' brief asks what it lacks
    for m in sorted(glob.glob(os.path.join(out, 'memories', 'memories-*.txt'))):
        d = stage(os.path.join(out, 'aux', os.path.basename(m)[:-4]), {**common, 'memories.txt': m, 'recipes.md': recipes})
        jobs.append((d, fill('memories.md', VERSION=version, N_FILES=open(m).read().count('\n##### FILE '), MEM_SCOPE=mem_scope)))
    wf = os.path.join(out, 'gh', 'ci-workflow.yml')  # the github stage fetched it; a copy on this machine can be stale
    wf = wf if os.path.exists(wf) else f'# {"/".join(CI_WORKFLOW)} was not fetched: this run skipped the GitHub stage\n'
    cc = os.path.join(out, 'gh', 'ci-callers.txt')
    cc = cc if os.path.exists(cc) else '# the callers were not checked: this run skipped the GitHub stage\n'
    d = stage(os.path.join(out, 'aux', 'audit'), {**common, 'skill-retro.SKILL.md': os.path.join(SKILLS, 'skill-retro', 'SKILL.md'),
                                                  'ci-workflow.yml': wf, 'ci-callers.txt': cc})
    words = lambda p: len(open(p).read().split())
    jobs.append((d, fill('audit.md', VERSION=version, SKILL_WORDS=words(common['SKILL.md']), POSTING_WORDS=words(common['posting.md']))))
    go(jobs)
    if fails:  # a merge over missing inputs would be cached and never revisited
        return version, costs, fails
    reports = sorted(glob.glob(os.path.join(out, 'readers', 'r*', 'report.md')))
    # 2. synthesizers, ten reader reports each
    jobs = []
    for k in range(0, len(reports), 10):
        files = {**common, **{f'report-{os.path.basename(os.path.dirname(r))[1:]}.md': r for r in reports[k:k + 10]}}
        jobs.append((stage(os.path.join(out, 'synth', f's{k // 10 + 1}'), files), fill('synth.md', VERSION=version)))
    go(jobs)
    if fails:
        return version, costs, fails
    cats = sorted(glob.glob(os.path.join(out, 'synth', 's*', 'report.md')))
    # 3. final mergers
    try:
        fr = subprocess.run(['git', '-C', args.repo, 'fetch', '-q', 'origin'], capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        fr = None
    if fr is None or fr.returncode != 0:
        fails.append(f'git fetch in {args.repo} failed, so the skill history would be stale: ' + ((fr.stderr.strip()[:120]) if fr else 'timed out'))
        return version, costs, fails
    hist = subprocess.run(['git', '-C', args.repo, 'log', 'origin/main', '--format=%ad %h %s', '--date=short', '--',
                           '.claude/skills/pr-review/'], capture_output=True, text=True).stdout
    full = subprocess.run(['git', '-C', args.repo, 'log', '-p', '--reverse', 'origin/main', '--format=commit %ad %h %s', '--date=short', '--',
                           '.claude/skills/pr-review/'], capture_output=True, text=True).stdout
    if not hist.strip():
        fails.append(f'no pr-review history from {args.repo}: pass --repo <querystore checkout>')
        return version, costs, fails
    fin = os.path.join(out, 'final'); D1, D2 = os.path.join(fin, 'skill-text'), os.path.join(fin, 'machinery')
    for x in (D1, D2):
        stage(x, {**common, 'measurements.md': os.path.join(out, 'measurements.md')})
        os.makedirs(os.path.join(x, 'runrecords'), exist_ok=True)
        for r in glob.glob(os.path.join(LESSONS, '*pr-review*.md')):
            if since < dt.datetime.fromtimestamp(os.path.getmtime(r), dt.timezone.utc) <= until:
                shutil.copy(r, os.path.join(x, 'runrecords'))
    stage(D2, {'challenges.md': os.path.join(out, 'challenges.md')})
    for i, c in enumerate(cats):
        a, b = split_catalog(open(c).read())
        open(os.path.join(D1, f'catalog-{i + 1}.md'), 'w').write(a)
        open(os.path.join(D2, f'catalog-{i + 1}-timesinks-practices.md'), 'w').write(b)
    for src, name in ((os.path.join(out, 'aux', 'audit', 'report.md'), 'auditor.md'), (os.path.join(out, 'github.md'), 'github.md')):
        if os.path.exists(src):
            shutil.copy(src, os.path.join(D1, name))
    for j in sorted(glob.glob(os.path.join(out, 'judges', '*', 'report.md'))):
        shutil.copy(j, os.path.join(D1, 'outcomes-' + os.path.basename(os.path.dirname(j)) + '.md'))
    for r in sorted(glob.glob(os.path.join(out, 'aux', 'memories-*', 'report.md'))):
        shutil.copy(r, os.path.join(D2, 'memreader-' + os.path.basename(os.path.dirname(r))[-2:] + '.md'))
    stage(D2, {'recipes.md': recipes})
    ledger_extracts(D1); ledger_extracts(D2)
    open(os.path.join(D1, 'pr-review-history.txt'), 'w').write(hist)
    open(os.path.join(D1, 'pr-review-history-full.txt'), 'w').write(full)
    go([(D1, fill('skill-text.md', VERSION=version, SESSIONS=sessions_n, WINDOW=window)),
        (D2, fill('machinery.md', VERSION=version, SESSIONS=sessions_n, WINDOW=window, N_MEM=n_mem, MEM_SCOPE=mem_scope))])
    return version, costs, fails


# ---------------------------------------------------------------- the run's window
def finished(run):
    return all(os.path.exists(os.path.join(run, 'final', x, 'report.md')) for x in ('skill-text', 'machinery'))


def resolve_window(args, started):
    """The run folder and its fixed window. A bare command resumes the newest unfinished run."""
    explicit = bool(args.since or args.until)
    out = args.out
    if not out and not explicit:
        runs = sorted(r for r in glob.glob(os.path.join(MINE_ROOT, '20*')) if os.path.exists(os.path.join(r, 'window.json')))
        auto = lambda r: (lambda w: w['from_watermark'] and not w.get('dry_run'))(json.load(open(os.path.join(r, 'window.json'))))
        open_runs = [r for r in runs if not finished(r) and auto(r)]
        out = open_runs[-1] if open_runs else None
    if not out:
        out = os.path.join(MINE_ROOT, started.strftime('%Y-%m-%d'))
        k = 2
        while os.path.exists(os.path.join(out, 'window.json')):
            out = os.path.join(MINE_ROOT, started.strftime('%Y-%m-%d') + f'-{k}'); k += 1
    wj = os.path.join(out, 'window.json')
    ms = getattr(args, 'memories_since', None)
    if os.path.exists(wj):
        w = json.load(open(wj))
        if explicit and (args.since and whole(args.since) != T(w['since']) or args.until and whole(args.until) != T(w['until'])):
            raise SystemExit(f'{out} holds another window ({w["since"]} to {w["until"]}); pass --out for a new folder')
        if ms and (not w.get('memories_since') or whole(ms) != T(w['memories_since'])):
            if os.path.isdir(os.path.join(out, 'memories')):  # read already: the readers would never see another start
                raise SystemExit(f'{out} read its memories from {w.get("memories_since") or "its window start"}, not {ms}; '
                                 'resume it without --memories-since')
            w['memories_since'] = iso(whole(ms))  # not read yet, so this run still takes the backfill, and keeps it
            json.dump(w, open(wj, 'w'))
        return out, T(w['since']), T(w['until']), w['from_watermark']
    if args.since:
        since = whole(args.since)
    elif os.path.exists(WATERMARK):
        since = T(open(WATERMARK).read().strip())
    else:
        raise SystemExit('no watermark: pass --since <ISO time> for the first run')
    until = whole(args.until) if args.until else started.replace(microsecond=0)  # as window.json and the watermark store it
    os.makedirs(out, exist_ok=True)
    json.dump({'since': iso(since), 'until': iso(until), 'from_watermark': not explicit, 'dry_run': bool(getattr(args, 'dry_run', False)),
               'memories_since': iso(whole(ms)) if ms else None}, open(wj, 'w'))  # a resumed run reads the memories its start chose
    return out, since, until, not explicit


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--since', help='ISO time, UTC unless it names a zone; default: the watermark in ~/.claude/pr-review-mining/MINED')
    ap.add_argument('--until', help='ISO time, UTC unless it names a zone; default: when the run started')
    ap.add_argument('--out', help='run folder; default: the newest unfinished run, else ~/.claude/pr-review-mining/<date>')
    ap.add_argument('--parallel', type=int, default=5, help='headless agents at once (default 5)')
    ap.add_argument('--chunk-chars', type=int, default=430000, help='corpus chunk size; one reader each')
    ap.add_argument('--model', help='model for the headless agents; default: the CLI default')
    ap.add_argument('--repo', default=os.path.join(HOME, 'Projects', 'openmrs', 'openmrs-module-querystore'),
                    help='querystore checkout, for dating skill rules')
    ap.add_argument('--no-github', action='store_true', help='skip the GitHub outcomes stage')
    ap.add_argument('--memories-since', help='ISO time: read memories changed since then, not since the window start (a backfill)')
    ap.add_argument('--dry-run', action='store_true', help='scan, corpus, measure, github and memories only; no agents, watermark kept')
    ap.add_argument('--self-test', action='store_true', help='check the measurements against synthetic transcripts, then exit')
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    started = dt.datetime.now(dt.timezone.utc)
    out, since, until, from_watermark = resolve_window(args, started)
    window = f'{iso(since)} to {iso(until)}'
    wj = os.path.join(out, 'window.json')
    ms = json.load(open(wj)).get('memories_since')  # a backfill's start: window.json keeps it, as the hint below does not
    mem_from = T(ms) if ms else since
    again = f'rerun with --out {shlex.quote(out)}' + (' --dry-run' if args.dry_run else '')  # resumes any run, re-mines and dry runs included
    print(f'window {window}; output {out}', flush=True)

    def hinted(stage, *a):
        """A stage that stops the run says how to resume it: a re-mine without --out would start a new folder."""
        try:
            return stage(*a)
        except SystemExit as e:
            raise SystemExit(f'{e}\nfix that, then {again}') from None
    sp = os.path.join(out, 'scan.json')
    sessions = json.load(open(sp)) if os.path.exists(sp) else scan(since, until)
    json.dump(sessions, open(sp, 'w'))
    if not sessions:  # remove only what this run wrote: a --out folder may hold other files
        for f in (wj, sp):
            os.remove(f)
        with contextlib.suppress(OSError):
            os.rmdir(out)
        print('no pr-review sessions in the window; nothing mined, watermark unchanged'); return
    cdir = os.path.join(out, 'corpus')
    if os.path.exists(os.path.join(cdir, 'stats.json')):
        st = json.load(open(os.path.join(cdir, 'stats.json'))); n_chunks, n_blocks = st['chunks'], st['sessions']
    else:
        n_chunks, n_blocks, st = hinted(build_corpus, sessions, since, until, load_private(), cdir, args.chunk_chars)
    print(f"sessions {n_blocks}; chunks {n_chunks}; background launches {st.get('async_launches', 0)}, background reports {st.get('bg_results', 0)}", flush=True)
    mp = os.path.join(out, 'measurements.md')
    if not os.path.exists(mp):
        measure(sessions, since, until, cdir, mp)
    print(open(mp).read(), flush=True)
    meta = json.load(open(os.path.join(cdir, 'sessions.json')))
    login, n_batches, gh_errors = ('', 0, []) if args.no_github else hinted(github, meta, since, until, out)
    mdir = os.path.join(out, 'memories')
    if os.path.isdir(mdir):
        n_mem = sum(open(m).read().count('\n##### FILE ') for m in glob.glob(os.path.join(mdir, 'memories-*.txt')))
    else:
        n_mem, _ = memories(mem_from, until, mdir)
    cp = os.path.join(out, 'challenges.md')
    if not os.path.exists(cp):
        challenges(since, until, cp)
    print(f'github: PRs for the judges {n_batches}, fetch errors {len(gh_errors)}; memories changed {n_mem}; '
          + open(cp).read().split('\n')[2], flush=True)
    if gh_errors:
        print(f'github fetch incomplete; {again} to fetch the rest before any agent runs:')
        print('\n'.join('  ' + e for e in gh_errors)); return
    if args.dry_run:
        print('dry run: no agents; watermark unchanged'); return
    version, costs, fails = hinted(agents, out, args, n_chunks, n_blocks, window, login, n_mem, since, until,
                                   memory_scope(mem_from, since, until))
    summary = [f'# Review mining {window}', '', f'- pr-review {version}; sessions {n_blocks}; chunks {n_chunks}; agents run now {len(costs)}; cost of this run ${sum(costs):.2f}.',
               '- Decision lists: `final/skill-text/report.md` (skill text) and `final/machinery/report.md` (scripts, hooks, recipes, memories).',
               '- Evidence: `measurements.md`, `github.md`, `readers/`, `synth/`, `judges/`, `aux/`; each agent\'s brief and stream in `<its folder>.log/`.'] + \
              (['', f'## Failures ({again} to resume)'] + ['- ' + f for f in fails] if fails else [])
    open(os.path.join(out, 'SUMMARY.md'), 'w').write('\n'.join(summary) + '\n')
    print('\n'.join(summary))
    if not from_watermark:
        print('watermark unchanged: --since or --until was given')
    elif args.no_github:
        print('watermark unchanged: --no-github skipped this window\'s outcomes; rerun without it to judge them')
    elif not finished(out) or fails:
        print(f'watermark unchanged: the run is incomplete; {again} to resume')
    elif not os.path.exists(WATERMARK) or T(open(WATERMARK).read().strip()) != since:
        print(f'watermark unchanged: another run moved it after this run began at {iso(since)}')
    else:
        open(WATERMARK, 'w').write(iso(until) + '\n')
        if os.path.exists(os.path.join(out, 'carried-next.json')):
            shutil.copy(os.path.join(out, 'carried-next.json'), CARRIED)
        print(f'watermark moved to {iso(until)}')


# ---------------------------------------------------------------- self-test
def self_test():
    """Synthetic transcripts with known answers; each check names the trap it guards."""
    global PROJECTS, PRS_FILE, MINE_ROOT, WATERMARK, CARRIED, SKILLS, LESSONS, HOME, run_agent
    tmp = tempfile.mkdtemp(); ok = True
    PROJECTS, PRS_FILE = os.path.join(tmp, 'projects'), os.path.join(tmp, 'PRS')
    MINE_ROOT = os.path.join(tmp, 'mining'); WATERMARK = os.path.join(MINE_ROOT, 'MINED'); CARRIED = os.path.join(MINE_ROOT, 'carried.json')
    fold = os.path.join(PROJECTS, '-Users-x-Projects-openmrs-openmrs-core'); os.makedirs(fold)
    other = os.path.join(PROJECTS, '-Users-x-Projects-openmrs-fhir2'); os.makedirs(other)
    t0 = dt.datetime(2026, 1, 1, 10, 0, tzinfo=dt.timezone.utc)
    at = lambda s: iso(t0 + dt.timedelta(seconds=s))
    L = [{'type': 'user', 'timestamp': at(0), 'message': {'content': 'Base directory for this skill: /h/.claude/skills/pr-review\n\nArguments: `https://github.com/openmrs/openmrs-core/pull/9999 --post`'}},
         {'type': 'assistant', 'timestamp': at(60), 'message': {'id': 'm1', 'usage': {'output_tokens': 100000}, 'content': [{'type': 'tool_use', 'id': 't1', 'name': 'Bash', 'input': {'command': 'mvn -q test'}}]}},
         {'type': 'assistant', 'timestamp': at(60), 'message': {'id': 'm1', 'usage': {'output_tokens': 100000}, 'content': [{'type': 'tool_use', 'id': 'a1', 'name': 'Agent', 'input': {'description': 'Refute finding', 'prompt': 'Try to refute this finding.', 'run_in_background': True}}]}},
         {'type': 'user', 'timestamp': at(180), 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 't1', 'content': 'x' * 50}]}},
         {'type': 'user', 'timestamp': at(181), 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'a1', 'content': ASYNC_ACK + '. agentId: z'}]}},
         {'type': 'assistant', 'timestamp': at(240), 'message': {'id': 'm2', 'usage': {'output_tokens': 50}, 'content': [{'type': 'text', 'text': 'Waiting on the refuter.'}]}},
         {'type': 'user', 'timestamp': at(840), 'message': {'content': '<task-notification>\n<summary>Agent "Refute finding" finished</summary>\n<status>completed</status>\n<result>REFUTED: the claim is wrong on base.</result>\n</task-notification>'}},
         {'type': 'user', 'timestamp': at(850), 'isMeta': True, 'message': {'content': 'Your claude.ai usage limit has reset. Continue the task.'}},
         {'type': 'assistant', 'timestamp': at(900), 'message': {'id': 'm3', 'usage': {'output_tokens': 70}, 'content': [{'type': 'text', 'text': 'Report: one finding, refuted.'}]}},
         {'type': 'user', 'timestamp': at(4000), 'message': {'content': 'is it ready to merge?'}},
         {'type': 'assistant', 'timestamp': at(9000), 'message': {'id': 'm4', 'usage': {'output_tokens': 10}, 'content': [{'type': 'text', 'text': 'LATE ENTRY after the window.'}]}}]
    path = os.path.join(fold, 'aaaaaaaa-0000.jsonl')
    open(path, 'w').write('\n'.join(json.dumps(x) for x in L) + '\n')
    # a session launched by bare number from another folder, for a number only the private list holds
    open(os.path.join(other, 'bbbbbbbb-0000.jsonl'), 'w').write(json.dumps(
        {'type': 'user', 'timestamp': at(100), 'message': {'content': 'Base directory for this skill: /h/.claude/skills/pr-review\n\nArguments: `4242`'}}) + '\n')
    # a private number written as repo#n, and a public #n control
    for sid, a in (('cccccccc', 'openmrs-core#4242'), ('dddddddd', '#1234 https://github.com/openmrs/openmrs-core/pull/5555')):
        open(os.path.join(other, sid + '-0000.jsonl'), 'w').write(json.dumps(
            {'type': 'user', 'timestamp': at(120), 'message': {'content': 'Base directory for this skill: /h/.claude/skills/pr-review\n\nArguments: `' + a + '`'}}) + '\n')
    # a PRS line with a URL and a note of several words, and a line with only a URL
    open(PRS_FILE, 'w').write('https://github.com/openmrs/openmrs-core/pull/9999 SEC-1 a note of several words\nhttps://github.com/openmrs/openmrs-core/pull/4242\n')

    def check(name, got, want):
        nonlocal ok
        good = got == want
        ok &= good
        print(f"{'ok  ' if good else 'FAIL'} {name}: got {got!r}, want {want!r}")

    since, until = t0 - dt.timedelta(hours=1), t0 + dt.timedelta(seconds=5000)
    ss = scan(since, until)
    check('scan finds every launch', len(ss), 4)
    main_s = [s for s in ss if s['sid'] == 'aaaaaaaa'][0]
    seg = timeline(main_s, since, until)
    # trap: a background agent's wait is idle time between turns, not a long tool call
    check('model seconds', round(seg['model']), 60 + 59 + 50)
    check('foreground tool seconds', round(seg['foreground tools']), 121)
    check('background wait seconds (not counted as model time)', round(seg['background agents and tasks']), 600)
    # trap: a meta notice ("usage limit has reset") is not the owner's reply
    check('a meta notice does not end the timeline', round(seg['other (mostly background waits ended by compaction)']), 10)
    check('timeline stops at the first typed reply (the 3,100 s the owner took is not counted)', round(sum(seg.values())), 900)
    out = os.path.join(tmp, 'corpus')
    n, b, tot = build_corpus(ss, since, until, load_private(), out, 100000)
    txt = open(os.path.join(out, 'chunk-01.txt')).read()
    # trap: background agents' reports arrive as task notifications, not tool results
    check('corpus carries the background report', 'REFUTED: the claim is wrong' in txt, True)
    check('corpus drops the launch acknowledgement', ASYNC_ACK in txt, False)
    check('corpus flags the private PR named with a note in PRS', 'PRIVATE PR' in [l for l in txt.split('\n') if 'aaaaaaaa' in l][0], True)
    check('corpus flags a bare private number launched from another folder', 'PRIVATE PR' in [l for l in txt.split('\n') if 'bbbbbbbb' in l][0], True)
    check('corpus flags a private number written as repo#n', 'PRIVATE PR' in [l for l in txt.split('\n') if 'cccccccc' in l][0], True)
    check('corpus leaves a public #n public', 'PRIVATE PR' in [l for l in txt.split('\n') if 'dddddddd' in l][0], False)
    check('corpus keeps the typed question', 'is it ready to merge?' in txt, True)
    # trap: entries after the window end belong to the next run
    check('corpus stops at the window end', 'LATE ENTRY' in txt, False)
    check('corpus control passes a healthy corpus', corpus_control({'async_launches': 10, 'bg_results': 8})[0], True)
    check('corpus control fails a corpus missing background reports', corpus_control({'async_launches': 401, 'bg_results': 1})[0], False)
    pr = refuter_pairs(out)
    check('refuter brief matched to its result', len(pr), 1)
    check('verdict signal read', bool(re.search(VERDICTS[0][1], pr[0][2])), True)
    measure([main_s], since, until, out, os.path.join(tmp, 'm.md'))
    m = open(os.path.join(tmp, 'm.md')).read()
    # trap: one response spans several lines that repeat its usage; count each message id once
    check('output tokens deduplicated by message id (100k once, not 200k)', 'median 100k' in m, True)
    check('refuter count in measurements', 'matched to results: 1; with a refuted, weakened or wrong signal: 1' in m, True)
    # trap: a Stop hook draws replies after the real report
    def report_of(replies):
        j = os.path.join(tmp, 'r.jsonl')
        open(j, 'w').write('\n'.join(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': r}]}}) for r in replies) + '\n')
        return final_text(j)[0]
    body = report_of(['R' * 3000, 'reworded lesson 16'])
    check('a short amendment is appended to the report', (body.startswith('R' * 3000), 'reworded lesson 16' in body), (True, True))
    check('a rewrite at least half as long replaces the report', report_of(['R' * 3000, 'W' * 1600]) == 'W' * 1600, True)
    # trap: a run resumed later must keep its first window, and an explicit window must not move the watermark
    ns = argparse.Namespace(since=None, until=None, out=None)
    os.makedirs(MINE_ROOT); open(WATERMARK, 'w').write(iso(since) + '\n')
    o1, s1, u1, fw1 = resolve_window(ns, t0)
    o2, s2, u2, fw2 = resolve_window(ns, t0 + dt.timedelta(days=1))
    check('a bare rerun resumes the unfinished run and its window', (o2 == o1, u2 == u1, fw1, fw2), (True, True, True, True))
    o3, s3, u3, fw3 = resolve_window(argparse.Namespace(since=iso(since), until=None, out=os.path.join(tmp, 'adhoc')), t0)
    check('an explicit --since does not start from the watermark', fw3, False)
    # trap: a dry run must never be resumed as next month's real run
    shutil.rmtree(MINE_ROOT); os.makedirs(MINE_ROOT); open(WATERMARK, 'w').write(iso(since) + '\n')
    od, *_ = resolve_window(argparse.Namespace(since=None, until=None, out=None, dry_run=True), t0)
    oreal, *_ = resolve_window(argparse.Namespace(since=None, until=None, out=None, dry_run=False), t0 + dt.timedelta(days=30))
    check('a bare run after a dry run starts its own window', oreal != od, True)
    # trap: a window ending mid-second is mined to that instant but stored, and resumed, to the whole second
    o4, s4, u4, _ = resolve_window(argparse.Namespace(since=None, until=None, out=os.path.join(tmp, 'usec')), t0 + dt.timedelta(microseconds=500000))
    check('a window ends on the whole second window.json stores', (u4.microsecond, T(json.load(open(os.path.join(o4, 'window.json')))['until']) == u4), (0, True))
    fr = argparse.Namespace(since='2026-01-01T09:00:00.5Z', until='2026-01-01T12:00:00.5Z', out=os.path.join(tmp, 'frac'))
    first = resolve_window(fr, t0)[:3]
    try:
        rerun = resolve_window(fr, t0)[:3]
    except SystemExit as e:
        rerun = str(e)
    check('a re-mine given fractional times resumes its whole-second window', (rerun == first, first[1].microsecond, first[2].microsecond), (True, 0, 0))
    # trap: a date with no zone was read as local time, shifting the window, and then failed against aware mtimes
    nz = argparse.Namespace(since='2026-01-01T09:00:00', until='2026-01-02', out=os.path.join(tmp, 'naive'))
    try:
        w1 = resolve_window(nz, t0)[:3]; w2 = resolve_window(nz, t0)[:3]
        got = (json.load(open(os.path.join(tmp, 'naive', 'window.json')))['since'], w1 == w2, isinstance(scan(w1[1], w1[2]), list))
    except (Exception, SystemExit) as e:
        got = repr(e)
    check('a time with no zone is read as UTC, resumed, and scanned', got, ('2026-01-01T09:00:00Z', True, True))
    # the github stage, against a fake gh: a 404 is skipped, and only comments inside the window count
    fake = os.path.join(tmp, 'bin'); os.makedirs(fake)
    pr = {'state': 'open', 'merged_at': None, 'title': 't', 'user': {'login': 'author'}}
    cm = [{'id': 1, 'user': {'login': 'tester'}, 'created_at': at(100), 'path': 'A.java', 'line': 3, 'body': 'ours'},
          {'id': 2, 'user': {'login': 'maint'}, 'created_at': at(200), 'path': 'A.java', 'line': 9, 'body': 'inside'},
          {'id': 3, 'user': {'login': 'maint'}, 'created_at': at(9000), 'path': 'A.java', 'line': 9, 'body': 'after the window'},
          {'id': 4, 'user': {'login': 'maint'}, 'created_at': at(-100), 'path': 'A.java', 'line': 9, 'body': 'before our review'}]
    json.dump({'pulls/9999': pr, 'pulls/9999/reviews': [], 'pulls/9999/comments': cm, 'issues/9999/comments': []}, open(os.path.join(tmp, 'gh.json'), 'w'))
    open(os.path.join(fake, 'gh'), 'w').write('#!' + sys.executable + '\nimport sys,json\na=sys.argv[1:]\n'
        'import os\nif a[:2]==["api","user"]: print("" if os.environ.get("FAKE_GH_NO_LOGIN") else "tester"); sys.exit(0)\n'
        'open(' + repr(os.path.join(tmp, 'gh-calls.log')) + ', "a").write(json.dumps(a) + "\\n")\n'
        'f=a[-1]; p=f.split("?")[0]; d=json.load(open(' + repr(os.path.join(tmp, 'gh.json')) + '))\n'
        'k=[x for x in d if f.endswith(x)] or [x for x in d if p.endswith(x)]\n'
        'import re\n'
        'if not k and re.search(r"/commits/[0-9a-f]{40}$", p): sys.stderr.write("gh: No commit found for SHA: x (HTTP 422)"); sys.exit(1)\n'
        'if not k: sys.stderr.write("gh: Not Found (HTTP 404)"); sys.exit(1)\n'
        'v=d[max(k,key=len)]\n'
        'if v=="__502__": sys.stderr.write("gh: Server Error (HTTP 502)"); sys.exit(1)\n'
        'if v=="__422__": sys.stderr.write("gh: Unprocessable (HTTP 422)"); sys.exit(1)\n'
        'if v=="__403__": sys.stderr.write("gh: Forbidden (HTTP 403)"); sys.exit(1)\n'
        'if isinstance(v,dict) and "latin1" in v: sys.stdout.buffer.write(v["latin1"].encode("latin-1")); sys.exit(0)\n'
        'sys.stdout.write(v) if "-H" in a and isinstance(v,str) else print(json.dumps(v))\n')
    os.chmod(os.path.join(fake, 'gh'), 0o755); old = os.environ['PATH']; os.environ['PATH'] = fake + os.pathsep + old
    try:
        gout = os.path.join(tmp, 'ghrun'); os.makedirs(gout)
        login, nb, errs = github(json.load(open(os.path.join(out, 'sessions.json'))), since, until, gout)
    finally:
        os.environ['PATH'] = old
    g = open(os.path.join(gout, 'github.md')).read()
    check('github: a 404 PR is listed as unreachable, not an error', ('openmrs/openmrs-core/5555' in g, 'openmrs/openmrs-core/9999' in g.split('Unreachable')[1], errs), (True, False, []))
    items = [i['body'] for b in json.load(open(os.path.join(gout, 'outcomes', 'batch-01.json'))) for i in b['their_comments_after_our_first_review']]
    check('github: only comments inside the window and after our review are judged', items, ['inside'])
    check('github: an open PR is carried to the next run', 'openmrs/openmrs-core/9999' in json.load(open(os.path.join(gout, 'carried-next.json'))), True)
    # trap: a review carried from an earlier run is earlier than this window's launch, and the earlier one wins
    meta = json.load(open(os.path.join(out, 'sessions.json')))
    for name, carried_ts, want in (('earlier', at(-500), at(-500)), ('later', at(3000), at(0))):
        json.dump({'openmrs/openmrs-core/9999': carried_ts}, open(CARRIED, 'w'))
        gdir = os.path.join(tmp, 'ghrun-' + name); os.makedirs(gdir)
        os.environ['PATH'] = fake + os.pathsep + old
        try:
            github(meta, since, until, gdir)
        finally:
            os.environ['PATH'] = old
        first_seen = json.load(open(os.path.join(gdir, 'outcomes', 'batch-01.json')))[0]['our_first_review_session']
        check(f'github: a carried review {name} than this window\'s launch gives the first review time', first_seen, want)
    os.remove(CARRIED)
    # trap: a PR open at the window's end is carried though it closed before the fetch; one closed inside the window is not
    gd = json.load(open(os.path.join(tmp, 'gh.json')))
    for n, closed in (('7777', at(9000)), ('7778', at(1000))):
        gd.update({f'pulls/{n}': {**pr, 'state': 'closed', 'closed_at': closed}, f'pulls/{n}/reviews': [], f'pulls/{n}/comments': [], f'issues/{n}/comments': []})
    json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    json.dump({'openmrs/openmrs-core/7777': at(0), 'openmrs/openmrs-core/7778': at(0)}, open(CARRIED, 'w'))
    gdir = os.path.join(tmp, 'ghrun-closed'); os.makedirs(gdir)
    os.environ['PATH'] = fake + os.pathsep + old
    try:
        github(meta, since, until, gdir)
    finally:
        os.environ['PATH'] = old
    nxt = json.load(open(os.path.join(gdir, 'carried-next.json')))
    check('github: a PR closed after the window\'s end is carried, one closed inside it is not', ('openmrs/openmrs-core/7777' in nxt, 'openmrs/openmrs-core/7778' in nxt), (True, False))
    os.remove(CARRIED)
    # trap: 4 of the 2026-12-06 judges' 10 misses were code no review of ours saw, a later commit's lines or a merge the
    # base broke; each item now says where it stands against our reviews. And the auditor read CI from a stale checkout.
    A_, B_, D_, E_, F_, H_, J_, K_ = 'a' * 40, 'b' * 40, 'd' * 40, 'e' * 40, 'f' * 40, '1' * 40, '2' * 40, '9' * 40
    mk = lambda i, when, commit, path, hunk, body: {'id': i, 'user': {'login': 'maint'}, 'created_at': at(when), 'path': path, 'line': 2,
                                                    'original_commit_id': commit, 'diff_hunk': hunk, 'side': 'RIGHT', 'body': body}
    gd = json.load(open(os.path.join(tmp, 'gh.json')))
    gd.update({'pulls/9998': {**pr, 'base': {'ref': 'master'}},
               'pulls/9998/reviews': [{'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(150), 'commit_id': A_, 'body': ''},
                                      {'user': {'login': 'maint'}, 'state': 'CHANGES_REQUESTED', 'submitted_at': at(260), 'commit_id': D_, 'body': 'needs a rebase'},
                                      {'user': {'login': 'maint'}, 'state': 'CHANGES_REQUESTED', 'submitted_at': at(270), 'commit_id': A_, 'body': 'same head body'},
                                      {'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(300), 'commit_id': E_, 'body': ''},
                                      {'id': 777, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(400), 'commit_id': F_, 'body': ''},
                                      {'id': 779, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(500), 'commit_id': H_, 'body': 'z'},
                                      {'id': 778, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(600), 'commit_id': J_, 'body': ''},
                                      {'user': {'login': 'maint'}, 'state': 'CHANGES_REQUESTED', 'submitted_at': at(320), 'commit_id': A_, 'body': 'earlier head body'},
                                      {'id': 780, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(700), 'commit_id': K_, 'body': ''}],
               'pulls/9998/comments': [mk(11, 120, B_, 'A.java', '@@ -1 +1,2 @@\n+int x = compute(y);', 'early'),
                                       mk(12, 200, A_, 'A.java', '@@ -1 +1,2 @@\n+int x = compute(y);', 'on our head'),
                                       mk(13, 210, B_, 'A.java', '@@ -1,2 +1,3 @@\n class A {\n+  int x = compute(y);', 'later line'),
                                       mk(14, 220, B_, 'B.java', '@@ -0,0 +1 @@\n+new file', 'new file'),
                                       mk(15, 250, E_, 'A.java', '@@ -1,2 +1,3 @@\n class A {\n+  int x = compute(y);', 'reviewed only after'),
                                       mk(16, 230, B_, 'C.java', '@@ -1,3 +1,4 @@\n protected void run() {\n+  if (!check(KEY,\n+      FALSE)) {', 'three lines'),
                                       {'id': 17, 'user': {'login': 'tester'}, 'created_at': at(400), 'path': 'A.java', 'in_reply_to_id': 12,
                                        'pull_request_review_id': 777, 'body': 'a reply of ours'},
                                       mk(18, 450, F_, 'A.java', '@@ -1,2 +1,3 @@\n class A {\n+  int x = compute(y);', 'after a reply'),
                                       mk(19, 240, B_, 'D.java', '@@ -1,2 +1,3 @@\n class D {\n+  String s = "x";', 'latin'),
                                       mk(20, 245, B_, 'A.java', '', 'no hunk'),
                                       mk(21, 550, B_, 'Z.java', '@@ -1,2 +1,3 @@\n class Z {\n+  int z = 1;', 'gone head'),
                                       {'id': 22, 'user': {'login': 'tester'}, 'created_at': at(600), 'path': 'A.java', 'pull_request_review_id': 778, 'body': 'new of ours'},
                                       {'id': 23, 'user': {'login': 'tester'}, 'created_at': at(600), 'path': 'A.java', 'in_reply_to_id': 12,
                                        'pull_request_review_id': 778, 'body': 'reply of ours'},
                                       mk(24, 650, J_, 'A.java', '@@ -1,2 +1,3 @@\n class A {\n+  int x = compute(y);', 'after a mixed review'),
                                       mk(25, 248, B_, 'G.java', '@@ -18,3 +18,3 @@\n line 18\n line 19\n+target = compute(q);', 'centre'),
                                       mk(26, 249, B_, 'K.java', '@@ -1,4 +1,5 @@\n class K {\n   int a = 1;\n \n+  int b = 2;', 'blank in block'),
                                       mk(27, 251, B_, 'L.js', '@@ -1 +1 @@\n+var a=1;', 'long line'),
                                       {**mk(28, 252, B_, 'A.java', '@@ -1,3 +1,2 @@\n class A {\n-  int x = compute(z);', 'left side'), 'side': 'LEFT'},
                                       {**mk(40, 262, B_, 'A.java', '@@ -1,2 +1,2 @@\n class A {\n   int x = compute(z);', 'left context'), 'side': 'LEFT'},
                                       {**mk(29, 253, B_, 'M.java', '@@ -41,6 +41,7 @@\n   if (s == null) {\n     if (s.isEmpty()) {\n'
                                             '       cache.clear();\n     }\n   }\n+  return null;', 'generic tail'), 'original_line': 9},
                                       {**mk(30, 254, B_, 'N.java', '@@ -41,6 +41,7 @@\n   if (s == null) {\n     if (s.isEmpty()) {\n'
                                             '       log();\n     }\n   }\n+  return null;', 'pure tie'), 'original_line': 47},
                                       {**mk(35, 257, B_, 'X.java', '@@ -1,11 +1,11 @@\n class X {\n   void f(String s) {\n     String t = s.trim();\n'
                                             + ''.join(f'     int v{n} = {n};\n' for n in range(4, 11)) + '+    use(t);', 'nine lines'),
                                        'line': 11, 'start_line': 3, 'original_line': 11, 'original_start_line': 3},
                                       mk(36, 258, B_, 'src/neu/Y.java', '@@ -1,2 +1,3 @@\n class Y {\n+  int n() { return n.intValue(); }', 'moved'),
                                       mk(37, 259, B_, 'src/new/W.java', '@@ -1,2 +1,3 @@\n class W {\n+  int w = 1;', 'renamed'),
                                       {**mk(42, 264, B_, 'Q.java', '@@ -30,2 +30,6 @@\n   public void save(Order o) {\n+    if (o == null) {\n'
                                             '+      log.debug("saving");\n+      return;\n+    }\n+    repo.save(o, Boolean.TRUE);', 'lookalike changed'), 'original_line': 35},
                                       mk(46, 750, K_, 'A.java', '@@ -1,2 +1,3 @@\n class A {\n+  int x = compute(y);', 'after an empty review'),
                                       mk(48, 269, 'c0' * 20, 'NEWR.java', '@@ -0,0 +1,2 @@\n+class R {\n+  int fresh = 1;', 'rebased new'),
                                       mk(49, 270, B_, 'src/new/Renamed.java', '@@ -1,3 +1,3 @@\n class Renamed {\n   int count = 0;\n+  int total = sum(values, true);', 'renamed edited'),
                                       {**mk(50, 271, B_, 'CP.java', '@@ -8,5 +8,2 @@\n   public void delete(Item i) {\n-    if (!Context.hasPrivilege(MANAGE)) {\n'
                                             '-      throw new Denied();\n-    }', 'copied guard'), 'side': 'LEFT'},
                                       mk(43, 265, B_, 'GN.java', '@@ -1,4 +1,7 @@\n class G {\n+  String risky(Date d) {\n+    return DateFormatUtils.format(d, "y");\n+  }', 'generic end'),
                                       {**mk(52, 273, B_, 'LC.java', '@@ -9,5 +9,2 @@\n   }\n \n-  void legacyCleanup() {\n-    purgeEverything();\n-  }',
                                             'generic context'), 'side': 'LEFT'},
                                       {**mk(53, 274, B_, 'LL.java', '@@ -1,3 +1,2 @@\n class L2 {\n-  String s = "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx";', 'long deleted'), 'side': 'LEFT'},
                                       {**mk(54, 275, B_, 'TB.java', '@@ -28,5 +28,2 @@\n   public void purge(Item i) {\n-    if (!Context.hasPrivilege(MANAGE)) {\n'
                                             '-      throw new Denied();\n-    }', 'twin methods'), 'side': 'LEFT', 'original_line': 31, 'line': 31},
                                       {**mk(51, 272, B_, 'HD.java', '@@ -1,2 +0,0 @@\n-  int ystart = 2;\n-  int x = compute(z);', 'deleted at the top'), 'side': 'LEFT'},
                                       {**mk(47, 268, B_, 'HD.java', '@@ -1,4 +1,2 @@\n class H {\n-  int ystart = 2;\n-  int x = compute(z);', 'half deleted'), 'side': 'LEFT'},
                                       {**mk(44, 266, B_, 'GD.java', '@@ -1,4 +1,1 @@\n class A {\n-  if (!allowed()) {\n-    throw new Denied();\n-  }', 'guard deleted'), 'side': 'LEFT'},
                                       {**mk(45, 267, B_, 'PR.java', '@@ -1,8 +1,8 @@\n' + ''.join(f'-  int a{n} = {n};\n+  int b{n} = {n};\n' for n in range(1, 9)).rstrip('\n'),
                                             'pairs'), 'line': 8, 'start_line': 1, 'original_line': 8, 'original_start_line': 1},
                                       {**mk(55, 276, B_, 'X.java', '@@ -1,11 +1,11 @@\n class X {\n   void f(String s) {\n     String t = s.trim();\n'
                                             + ''.join(f'     int v{n} = {n};\n' for n in range(4, 11)) + '+    use(t);', 'both panes'),
                                        'line': 11, 'start_line': 3, 'original_line': 11, 'original_start_line': 3, 'start_side': 'LEFT'},
                                       mk(41, 263, B_, 'IN.java', '@@ -44,5 +44,7 @@\n   void save(Item item) {\n     check(item);\n     log(item);\n'
                                          '+    audit(item);\n+    audit2(item);\n     return repo.save(item, Boolean.FALSE);', 'inserted above'),
                                       mk(38, 260, B_, 'OC.java', '@@ -1,6 +1,6 @@\n class O {\n   void f() {\n     int a = 1;\n     int b = 2;\n     int c = 3;\n'
                                          '+    if (!Boolean.parseBoolean(someVeryLongConfigurationPropertyNameThatGoesOnAndOnForAWhile)) {', 'one char'),
                                       mk(39, 261, B_, 'api/pom.xml', '@@ -1,2 +1,3 @@\n <project>\n+  <artifactId>api</artifactId>', 'pom'),
                                       mk(34, 256, B_, 'C2.java', '@@ -1,3 +1,4 @@\n protected void run() {\n+  if (!check(KEY,\n+      FALSE)) {', 'weak second'),
                                       {**mk(32, 255, B_, 'Q.java', '@@ -30,2 +30,6 @@\n   public void save(Order o) {\n+    if (o == null) {\n'
                                             '+      log.debug("saving");\n+      return;\n+    }\n     repo.save(o, Boolean.FALSE);', 'lookalike'), 'original_line': 35}],
               'issues/9998/comments': [], f'contents/A.java?ref={A_}': 'class A {\n  int x = compute(z);\n}\n',
               f'contents/D.java?ref={A_}': {'latin1': 'class D {\n  String s = "\u00e9";\n}\n'},
               f'contents/G.java?ref={A_}': ''.join('target = compute(r);\n' if n == 20 else f'line {n}\n' for n in range(1, 31)),
               f'commits/{A_}': {'sha': A_}, f'commits/{E_}': {'sha': E_},
               f'contents/K.java?ref={A_}': 'class K {\n  int a = 1;\n\n  int b = 2;\n}\n',
               f'contents/L.js?ref={A_}': 'var a=1;' + 'x' * 5000 + '\n',
               f'contents/M.java?ref={A_}': ''.join(['void one() {\n  if (s == null) {\n    if (s.isEmpty()) {\n      log();\n    }\n  }\n  return null;\n}\n']
                                                    + [f'int pad{n};\n' for n in range(9, 41)]
                                                    + ['void risky() {\n  if (s == null) {\n    if (s.isEmpty()) {\n      cache.clear();\n    }\n  }\n  return null;\n}\n']),
               f'contents/Q.java?ref={A_}': ''.join(['class Q {\n  public void load(Order o) {\n    if (o == null) {\n      log.debug("loading");\n'
                                                     '      return;\n    }\n    repo.load(o);\n  }\n'] + [f'  int pad{n};\n' for n in range(9, 30)]
                                                    + ['  public void save(Order o) {\n    repo.save(o, Boolean.FALSE);\n  }\n}\n']),
               f'compare/{A_}...{B_}': {'files': [{'filename': 'B.java', 'status': 'added'}, {'filename': 'src/neu/Y.java', 'status': 'added'},
                                                  {'filename': 'src/old/Y.java', 'status': 'removed'},
                                                  {'filename': 'src/new/W.java', 'status': 'renamed', 'previous_filename': 'src/was/W.java'},
                                                  {'filename': 'api/pom.xml', 'status': 'added'}, {'filename': 'legacy/pom.xml', 'status': 'removed'},
                                                  {'filename': 'src/new/Renamed.java', 'status': 'added'}, {'filename': 'src/old/Original.java', 'status': 'removed'}]},
               f"compare/{A_}...{'c0' * 20}": {'merge_base_commit': {'sha': 'c1' * 20}, 'files': [{'filename': 'NEWR.java', 'status': 'added'}]},
               f'contents/src/old/Original.java?ref={A_}': 'class Original {\n  int count = 0;\n  int total = sum(values, false);\n}\n',
               f'contents/CP.java?ref={A_}': 'class C {\n  public void save(Item i) {\n    if (!Context.hasPrivilege(MANAGE)) {\n      throw new Denied();\n    }\n'
                                             '    repo.save(i);\n  }\n  public void delete(Item i) {\n    repo.delete(i);\n  }\n}\n',
               f'contents/LC.java?ref={A_}': 'class L {\n  void a() {\n    if (x) {\n      y();\n    }\n  }\n  void b() {\n    z();\n  }\n\n'
                                             '  void legacyCleanup() {\n    purgeEverything();\n  }\n}\n',
               f'contents/LL.java?ref={A_}': 'class L2 {\n  String s = "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx";\n}\n',
               f'contents/TB.java?ref={A_}': 'class T {\n  public void purge(Item i) {\n    if (!Context.hasPrivilege(MANAGE)) {\n      throw new Denied();\n    }\n'
                                             '    a();\n  }\n' + ''.join(f'  int pad{n};\n' for n in range(8, 28)) + '  public void purge(Item i) {\n    b();\n  }\n}\n',
               f'contents/HD.java?ref={A_}': 'class H {\n  int other = 1;\n  int x = compute(z);\n}\n',
               f'contents/GN.java?ref={A_}': 'class G {\n  void a() {\n    x();\n  }\n}\n',
               f'contents/GD.java?ref={A_}': 'class A {\n  int x = compute(z);\n}\n',
               f'contents/PR.java?ref={A_}': ''.join(f'  int a{n} = {n};\n' for n in range(1, 9)),
               f'contents/IN.java?ref={A_}': ''.join(f'  int f{n} = {n};\n' for n in range(1, 45))
                                             + '  void save(Item item) {\n    check(item);\n    log(item);\n    return repo.save(item, Boolean.FALSE);\n  }\n'
                                             + ''.join(f'  int g{n} = {n};\n' for n in range(50, 90)),
               f'contents/OC.java?ref={A_}': 'class O {\n  void f() {\n    int a = 1;\n    int b = 2;\n    int c = 3;\n'
                                             '    if (Boolean.parseBoolean(someVeryLongConfigurationPropertyNameThatGoesOnAndOnForAWhile)) {\n      go();\n    }\n  }\n}\n',
               f'contents/legacy/pom.xml?ref={A_}': '<project>\n  <artifactId>legacy</artifactId>\n</project>\n',
               f'contents/X.java?ref={A_}': 'class X {\n  void f(String s) {\n    String t = s.trim();\n' + ''.join(f'    int v{n} = {n};\n' for n in range(4, 11))
                                            + '    use(t);\n  }\n}\n',
               f'contents/src/old/Y.java?ref={A_}': 'class Y {\n  int n() { return n.intValue(); }\n}\n',
               f'contents/src/was/W.java?ref={A_}': 'class W {\n  int w = 1;\n}\n',
               f'contents/C2.java?ref={A_}': 'protected void run() {\n  if (!helper(KEY,\n      value)) {\n    stop();\n  }\n}\n'
                                             + ''.join(f'int pad{n};\n' for n in range(7, 30)) + '  x = FALSE;\n',
               f'contents/N.java?ref={A_}': ''.join(['void one() {\n  if (s == null) {\n    if (s.isEmpty()) {\n      log();\n    }\n  }\n  return null;\n}\n']
                                                    + [f'int pad{n};\n' for n in range(9, 41)]
                                                    + ['void two() {\n  if (s == null) {\n    if (s.isEmpty()) {\n      log();\n    }\n  }\n  return null;\n}\n']),
               'repos/openmrs/openmrs-module-r1/contents/.github/workflows/claude-pr-review.yml':
                   'on:\n  workflow_call:\n    inputs:\n      skill_url:\n        description: "override"\njobs:\n  r:\n'
                   '    uses: openmrs/openmrs-contrib-gha-workflows/.github/workflows/claude-pr-review.yml@main\n',
               'repos/openmrs/openmrs-module-r2/contents/.github/workflows/claude-pr-review.yml':
                   '    uses: openmrs/openmrs-contrib-gha-workflows/.github/workflows/claude-pr-review.yml@main\n    with:\n      skill_url: >-\n'
                   '        https://x/old/SKILL.md\n',
               'repos/openmrs/openmrs-module-c1/contents/.github/workflows/claude-pr-review.yml':
                   'jobs:\n  review:\n    uses: openmrs/openmrs-contrib-gha-workflows/.github/workflows/claude-pr-review.yml@main\n'
                   '  other:\n    uses: openmrs/other/.github/workflows/x.yml@main\n    with:\n      skill_url: https://example.invalid/OTHER.md\n',
               'repos/openmrs/openmrs-module-f1/contents/.github/workflows/claude-pr-review.yml':
                   'jobs:\n  review:  # the review job\n    uses: openmrs/openmrs-contrib-gha-workflows/.github/workflows/claude-pr-review.yml@main\n'
                   '    with: { skill_url: https://x/flow/SKILL.md, model: m }\n  other:\n    uses: openmrs/other/.github/workflows/x.yml@main\n'
                   '    with:\n      skill_url: https://example.invalid/OTHER2.md\n',
               'repos/openmrs/openmrs-module-q/contents/.github/workflows/claude-pr-review.yml':
                   "    uses: 'openmrs/openmrs-contrib-gha-workflows/.github/workflows/claude-pr-review.yml@ba283b89'\n",
               'search/code': {'items': [{'repository': {'full_name': r}, 'path': f} for r, f in (
                   ('openmrs/openmrs-core', '.github/workflows/claude-pr-review.yml'), ('openmrs/openmrs-contrib-cluster', '.github/workflows/claude-pr-review.yaml'),
                   ('openmrs/openmrs-contrib-gha-workflows', '.github/workflows/claude-pr-review.yml'),
                   ('openmrs/openmrs-module-q', '.github/workflows/claude-pr-review.yml'), ('openmrs/openmrs-module-r1', '.github/workflows/claude-pr-review.yml'),
                   ('openmrs/openmrs-module-r2', '.github/workflows/claude-pr-review.yml'), ('openmrs/openmrs-module-c1', '.github/workflows/claude-pr-review.yml'),
                   ('openmrs/openmrs-module-f1', '.github/workflows/claude-pr-review.yml'))]},
               'repos/openmrs/openmrs-core/contents/.github/workflows/claude-pr-review.yml':
                   'jobs:\n  r:\n    uses: openmrs/openmrs-contrib-gha-workflows/.github/workflows/claude-pr-review.yml@main\n',
               'repos/openmrs/openmrs-contrib-cluster/contents/.github/workflows/claude-pr-review.yaml':
                   '    uses: openmrs/openmrs-contrib-gha-workflows/.github/workflows/claude-pr-review.yml@ba283b89\n    with:\n'
                   '      skill_url: ${{ vars.SKILL_URL }}\n',
               f'contents/C.java?ref={A_}': 'protected void run() {\n  if (!helper(KEY,\n      value)) {\n    stop();\n  }\n}\n'
                                            'void other() {\n  x = FALSE;\n}\n',
               'repos/openmrs/openmrs-core/commits': [{'sha': 'c' * 40, 'commit': {'committer': {'date': at(240)}, 'message': 'Merge #71\n\nbody'}}],
               'repos/openmrs/openmrs-contrib-gha-workflows/contents/.github/workflows/claude-pr-review.yml': 'name: claude-pr-review\n'})
    json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    E2, A2, F2 = '3' * 40, '4' * 40, '5' * 40
    gd.update({'pulls/9993': {**pr, 'base': {'ref': 'master'}}, 'issues/9993/comments': [],
               'pulls/9993/reviews': [{'id': 1, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(100), 'commit_id': E2, 'body': 'x'},
                                      {'id': 2, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(200), 'commit_id': A2, 'body': 'y'},
                                      {'id': 99, 'user': {'login': 'maint'}, 'state': 'COMMENTED', 'submitted_at': at(250), 'commit_id': A2, 'body': ''},
                                      {'id': 98, 'user': {'login': 'maint'}, 'state': 'COMMENTED', 'submitted_at': at(298), 'commit_id': A2, 'body': ''}],
               'pulls/9993/comments': [{**mk(59, -10, A2, 'T.java', '@@ -1,2 +1,3 @@\n class T {\n+  riskyCall(x);', 'drafted before, seen after'),
                                        'pull_request_review_id': 99},
                                       {**mk(60, 150, A2, 'T.java', '@@ -1,2 +1,3 @@\n class T {\n+  riskyCall(x);', 'ours, drafted early'),
                                        'user': {'login': 'tester'}, 'pull_request_review_id': 2},
                                       {**mk(61, 300, A2, 'T.java', '@@ -1,2 +1,3 @@\n class T {\n+  riskyCall(x);', 'made after its review'),
                                        'pull_request_review_id': 98},
                                       mk(33, 300, F2, 'R.java', '@@ -1,2 +1,3 @@\n class R {\n+  int risky = 1;', 'older head later'),
                                       mk(56, 301, F2, 'S.java', '@@ -1,5 +1,5 @@\n class S {\n   void take(Loc loc, int qty) {\n     check(loc);\n'
                                          '     count(qty);\n-    stockService.reserve(loc, qty);\n+    stockService.reserve(loc, qty, Boolean.FALSE);', 'held by the newer head'),
                                       {**mk(57, 302, F2, 'U.java', '@@ -1,6 +1,3 @@\n class U {\n   void purge(Item i) {\n-    if (!allowed(i)) {\n'
                                             '-      throw new Denied();\n-    }', 'deletion seen at an older head'), 'side': 'LEFT'},
                                       {**mk(58, 303, F2, 'W.java', '@@ -1,6 +1,3 @@\n class W {\n   void purge(Item i) {\n-    if (!allowed(i)) {\n'
                                             '-      throw new Denied();\n-    }', 'guard moved, not deleted'), 'side': 'LEFT'}],
               f'contents/R.java?ref={E2}': 'class R {\n  int risky = 1;\n}\n', f'contents/R.java?ref={A2}': 'class R {\n}\n',
               f'contents/T.java?ref={E2}': 'class T {\n}\n', f'contents/T.java?ref={A2}': 'class T {\n  riskyCall(x);\n}\n',
               f'contents/S.java?ref={E2}': 'class S {\n  void take(Loc loc, int qty) {\n    check(loc);\n    count(qty);\n'
                                            '    stockService.reserve(loc, qty);\n    done();\n  }\n}\n',
               f'contents/S.java?ref={A2}': 'class S {\n  void take(Loc loc, int qty) {\n    check(loc);\n    count(qty);\n'
                                            '    log.debug("reserving");\n    stockService.reserve(loc, qty, Boolean.FALSE);\n    done();\n  }\n}\n',
               f'contents/U.java?ref={E2}': 'class U {\n  void purge(Item i) {\n    repo.purge(i);\n  }\n}\n',
               f'contents/W.java?ref={E2}': 'class W {\n  void purge(Item i) {\n    check(i);\n    repo.purge(i);\n    log(i);\n    audit(i);\n  }\n'
                                            '  void check(Item i) {\n    if (!allowed(i)) {\n      throw new Denied();\n    }\n  }\n}\n',
               f'contents/W.java?ref={A2}': 'class W {\n  void purge(Item i) {\n    if (!allowed(i)) {\n      throw new Denied();\n'
                                            '    }\n    repo.purge(i);\n  }\n}\n',
               f'contents/U.java?ref={A2}': 'class U {\n  void purge(Item i) {\n    if (!allowed(i)) {\n      throw new Denied();\n'
                                            '    }\n    repo.purge(i);\n  }\n}\n'})
    json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    X2, Y2, Z2 = '6' * 40, '7' * 40, '8' * 40
    gd.update({'pulls/9992': {**pr, 'base': {'ref': 'master'}}, 'issues/9992/comments': [], 'pulls/9992/comments': [],
               'pulls/9992/reviews': [{'id': 1, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(200), 'commit_id': X2, 'body': 'x'},
                                      {'id': 2, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(100), 'commit_id': Y2, 'body': 'y'},
                                      {'id': 3, 'user': {'login': 'maint'}, 'state': 'CHANGES_REQUESTED', 'submitted_at': at(300), 'commit_id': Z2, 'body': 'order'}]})
    json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    json.dump({'openmrs/openmrs-core/9998': at(0), 'openmrs/openmrs-core/9993': at(0), 'openmrs/openmrs-core/9992': at(0)}, open(CARRIED, 'w'))
    gdir = os.path.join(tmp, 'ghrun-heads'); os.makedirs(gdir)
    open(os.path.join(tmp, 'gh-calls.log'), 'w').close()
    os.environ['PATH'] = fake + os.pathsep + old
    try:
        github(meta, since, until, gdir)
    except Exception as e:  # reported by the checks below, not as a crash that skips the rest
        print('github raised', repr(e))
    finally:
        os.environ['PATH'] = old
    bp = os.path.join(gdir, 'outcomes', 'batch-01.json')
    b98 = ([b for b in json.load(open(bp)) if b['pr'].endswith('/9998')] if os.path.exists(bp) else [{}])[0] or {'our_reviews': None}
    got = {i['body']: i.get('code_at_our_last_head') for i in b98.get('their_comments_after_our_first_review', [])}
    lat, reb, aft, same, three = (got.get(x) for x in ('later line', 'needs a rebase', 'reviewed only after', 'same head body', 'three lines'))
    lat1 = got.get('latin')
    blk, lng, ear = got.get('blank in block'), got.get('long line'), got.get('earlier head body')
    gen, tie = got.get('generic tail'), got.get('pure tie')
    look = got.get('lookalike')
    b93 = ([b for b in json.load(open(bp)) if b['pr'].endswith('/9993')] if os.path.exists(bp) else [{}])[0] or {}
    by93 = {i['body']: i.get('code_at_our_last_head') for i in b93.get('their_comments_after_our_first_review', [])}
    older = [by93.get('older head later')]
    dr = [i for i in b93.get('their_comments_after_our_first_review', []) if i['body'] == 'drafted before, seen after']
    check('github: a comment GitHub made after the time its review was submitted is dated when it was made (311 real ones, up to 2 s)',
          [i['when'] for i in b93.get('their_comments_after_our_first_review', []) if i['body'] == 'made after its review'], [at(300)])
    po = [x['when'] for x in b93.get('our_posted_comments', []) if x['body'] == 'ours, drafted early']
    check('github: a comment is dated when its review was submitted, not when drafted, theirs and ours, so a review of ours in '
          'between counts as before it',
          ([(i['when'], i.get('code_at_our_last_head')) for i in dr], po), ([(at(250), 'on a head we reviewed')], [at(200)]))
    nh, ds, mg = by93.get('held by the newer head'), by93.get('deletion seen at an older head'), by93.get('guard moved, not deleted')
    check('github: a head where the line stands unchanged wins over an older one whose block scores higher; a head where the '
          'deletion was already made wins over one where its lines still stand, and a guard moved elsewhere is no deletion',
          ((nh.get('head'), nh.get('line_identical')) if isinstance(nh, dict) else nh,
           (ds.get('head'), ds.get('deleted_lines_stand')) if isinstance(ds, dict) else ds,
           (mg.get('head'), mg.get('deleted_lines_stand')) if isinstance(mg, dict) else mg),
          ((A2[:12], True), (E2[:12], False), (A2[:12], True)))
    check('github: a line under added lines is shown where it stands, beside a lookalike the block matched; a later review of an older '
          'commit does not hide the head that held the line',
          (look.get('line_identical') if isinstance(look, dict) else look,
           '31:     repo.save(o, Boolean.FALSE);' in (look.get('lines', '').split('\n') if isinstance(look, dict) else []),
           [(o.get('head'), o.get('best_match')) if isinstance(o, dict) else o for o in older]),
          (True, True, [(E2[:12], 1.0)]))
    nine, mv, rn = got.get('nine lines'), got.get('moved'), got.get('renamed')
    wh = {i['body']: (i['where'], i.get('raised_on_lines', '')) for i in b98.get('their_comments_after_our_first_review', [])}
    check('github: a range from one pane of the diff to the other names both sides and is read from its last line',
          (wh.get('both panes', ('', ''))[0], len(wh.get('both panes', ('', ''))[1].split('\n'))), ('X.java:L3-R11', 6))
    la = '  String q = "' + 'SELECT a.b, c.d FROM t ' * 12 + 'WHERE x = 1";'
    lm = match('f' * 40, ['class Q {', la.replace('x = 1', 'x = 2'), '}'], ['class Q {', la.strip()], 2)
    ld = match_deleted('f' * 40, ['class Q {', la.replace('x = 1', 'x = 2'), '  int x = 1;', '}'], ['class Q {', la.strip()], ['int x = 1;'])
    check('github: lines alike in their first 200 characters and not after read below 1.0, and not as identical, deleted ones too',
          (lm['best_match'] < 1.0, lm['line_identical'], ld['best_match'] < 1.0), (True, False, True))
    b92 = ([b for b in json.load(open(bp)) if b['pr'].endswith('/9992')] if os.path.exists(bp) else [{}])[0] or {}
    order = [i.get('code_at_our_last_head') for i in b92.get('their_comments_after_our_first_review', [])]
    check('github: a long comment carries its whole range, and its first line reaches the judges; a moved or renamed file is matched at its old '
          'path; reviews out of order still give the latest as the last head',
          (wh.get('nine lines', ('', ''))[0], 's.trim()' in wh.get('nine lines', ('', ''))[1],
           isinstance(nine, dict) and '3:     String t = s.trim();' in nine['lines'].split('\n'),
           (mv.get('possibly_moved_from'), mv.get('best_match')) if isinstance(mv, dict) else mv, (rn.get('moved_from'), rn.get('best_match')) if isinstance(rn, dict) else rn,
           [o.get('our_last_head_before_it') if isinstance(o, dict) else o for o in order]),
          ('X.java:3-11', True, True, ('src/old/Y.java', 1.0), ('src/was/W.java', 1.0), [X2[:12]]))
    check('transient: a server error, a 429, a timeout or a rate-limit 403 may clear; a plain 403 will not',
          [transient(RuntimeError(x)) for x in ('gh: Server Error (HTTP 502)', 'gh: too many (HTTP 429)', 'gh api x: timed out',
                                                'gh: API rate limit exceeded for user (HTTP 403)', 'gh: Forbidden (HTTP 403)',
                                                'error connecting to api.github.com', 'read tcp: connection reset by peer', 'gh: Gone (HTTP 410)')],
          [True, True, True, True, False, True, True, False])
    lc = got.get('lookalike changed')
    check('github: a changed line that matches strongly outside the block\'s window gets a second window there',
          ((lc.get('the_line_itself') or {}).get('lines', '').split('\n')[5:6] if isinstance(lc, dict) else lc),
          ['31:     repo.save(o, Boolean.FALSE);'])
    check('github: an empty review with no comments is a review of its head, not a thread reply', got.get('after an empty review'), 'on a head we reviewed')
    rb, re_, cpg = got.get('rebased new'), got.get('renamed edited'), got.get('copied guard')
    check('github: after a rebase the compare cannot call a file new; a file renamed and edited is offered at its old path; a deleted guard '
          'with a copy in another method does not stand',
          (isinstance(rb, str) and 'rebased since' in rb, (re_.get('possibly_moved_from') if isinstance(re_, dict) else re_),
           (cpg.get('deleted_lines_stand') if isinstance(cpg, dict) else cpg)),
          (True, 'src/old/Original.java', False))
    tw = got.get('twin methods')
    check('github: between two identical places before a deletion, the line the comment names decides', (tw.get('deleted_lines_stand') if isinstance(tw, dict) else tw), False)
    gc, ld = got.get('generic context'), got.get('long deleted')
    check('github: a deletion after generic lines (`}`, a blank) is placed by its own lines; a deleted line over 300 characters is read whole',
          tuple((x.get('deleted_lines_stand') if isinstance(x, dict) else x) for x in (gc, ld)), (True, True))
    top = got.get('deleted at the top')
    check('github: a deletion with no unchanged line before it is matched as a block, and does not stand where an earlier line never did',
          ((top.get('line_identical'), top.get('deleted_lines_stand'), top.get('base_side')) if isinstance(top, dict) else top), (True, False, True))
    half = got.get('half deleted')
    check('github: a deletion whose last line stands at our head but an earlier one never did does not stand as a whole',
          ((half.get('line_identical'), half.get('deleted_lines_stand')) if isinstance(half, dict) else half), (True, False))
    gen2, gd2 = got.get('generic end'), got.get('guard deleted')
    pairs = [i.get('raised_on_lines', '') for i in b98.get('their_comments_after_our_first_review', []) if i['body'] == 'pairs']
    calls2 = [json.loads(x) for x in open(os.path.join(tmp, 'gh-calls.log'))]
    check('github: a generic last line whose code our head lacks is not read as unchanged; a deleted guard our head never had does not stand; '
          'a range of -/+ pairs keeps its first line; a commit is checked on one page',
          ((gen2.get('line_identical') if isinstance(gen2, dict) else gen2), (gd2.get('deleted_lines_stand') if isinstance(gd2, dict) else gd2),
           [x.split('\n')[0] for x in pairs],
           [c for c in calls2 if re.search(r'/commits/[0-9a-f]{40}$', c[-1]) and '--paginate' in c]),
          (False, False, ['+  int b1 = 1;'], []))
    ins = got.get('inserted above')
    check('github: a line with lines added above it since our head is centred on and read as unchanged',
          ((ins.get('line_identical'), '48:     return repo.save(item, Boolean.FALSE);' in ins['lines'].split('\n')) if isinstance(ins, dict) else ins),
          (True, True))
    one, pom = got.get('one char'), got.get('pom')
    check('github: a one-character change is not identical and scores under 1.0; a removed file of the same name without the line is no move; '
          'each review body queries its own window',
          ((one.get('line_identical'), one.get('best_match') < 1.0) if isinstance(one, dict) else one,
           (pom.get('possibly_moved_from'), pom.get('line_identical')) == ('legacy/pom.xml', False) if isinstance(pom, dict) else pom,
           {'sha': ['master'], 'since': [at(300)], 'until': [at(320)], 'per_page': ['100']} in
           [urllib.parse.parse_qs(urllib.parse.urlsplit(json.loads(x)[-1]).query) for x in open(os.path.join(tmp, 'gh-calls.log'))
            if json.loads(x)[-1].startswith('repos/openmrs/openmrs-core/commits?')]),
          ((False, True), True, True))
    weak = got.get('weak second')
    check('github: a line that matches only weakly elsewhere gets no second window', isinstance(weak, dict) and 'the_line_itself' not in weak, True)
    check('github: a generic ending matches the method its earlier lines name, and a tie goes to the line the comment names',
          (isinstance(gen, dict) and '44:       cache.clear();' in gen['lines'].split('\n') and '4:       log();' not in gen['lines'].split('\n'),
           isinstance(tie, dict) and '47:   return null;' in tie['lines'].split('\n') and '7:   return null;' not in tie['lines'].split('\n')),
          (True, True))
    check('github: a blank line among the matched ones keeps identical code at 1.0; a megabyte line reaches the judges cut; a review body on an '
          'earlier head we reviewed counts as on one; a LEFT comment is on the base\'s side, not a deleted line',
          ((blk or {}).get('best_match') if isinstance(blk, dict) else blk,
           max(len(x) for x in lng['lines'].split('\n')) <= 310 if isinstance(lng, dict) else lng,
           ((ear.get('on_a_head_we_reviewed'), ear.get('our_last_head_before_it')) if isinstance(ear, dict) else ear),
           got.get('left side'), (got.get('left context') or {}).get('base_side', 'none') if isinstance(got.get('left context'), dict) else got.get('left context')),
          (1.0, True, (True, E_[:12]), {'head': A_[:12], 'best_match': 1.0, 'lines': '1: class A {\n2:   int x = compute(z);\n3: }\n4: ',
                                         'line_identical': True, 'base_side': True, 'deleted_lines_stand': True}, 'none'))
    calls_ = [json.loads(x)[-1] for x in open(os.path.join(tmp, 'gh-calls.log'))]
    base_q = [urllib.parse.parse_qs(urllib.parse.urlsplit(c).query) for c in calls_ if c.startswith('repos/openmrs/openmrs-core/commits?')]
    raw = {i['body']: i.get('raised_on_lines') for i in b98.get('their_comments_after_our_first_review', [])}
    cen = got.get('centre')
    check('github: the base query names the branch and the window from our last review before the item; the workflow is read on its default branch',
          ({'sha': ['master'], 'since': [at(150)], 'until': [at(260)], 'per_page': ['100']} in base_q,
           'repos/openmrs/openmrs-contrib-gha-workflows/contents/.github/workflows/claude-pr-review.yml' in calls_),
          (True, True))
    check('github: a head GitHub no longer serves is said so; a review mixing a new comment with a reply is a review; the lines are centred on the match; '
          'the item carries the lines it was raised on',
          (got.get('gone head'), got.get('after a mixed review'),
           isinstance(cen, dict) and all(f'{n}: line {n}' in cen['lines'] for n in (15, 25)) and not any(f'{n}: line {n}' in cen['lines'] for n in (14, 26)),
           (raw.get('later line') or '').split('\n')[-1]),
          (f'{H_[:12]}, the last head we reviewed before it, is no longer served by GitHub', 'on a head we reviewed', True, '+  int x = compute(y);'))
    check('github: the callers of the shared workflow are listed with any skill_url each passes, the shared repository left out',
          open(os.path.join(gdir, 'gh', 'ci-callers.txt')).read().split('\n')[1:] if os.path.exists(os.path.join(gdir, 'gh', 'ci-callers.txt')) else None,
          ['openmrs/openmrs-contrib-cluster .github/workflows/claude-pr-review.yaml: calls it @ba283b89; skill_url ${{ vars.SKILL_URL }}',
           'openmrs/openmrs-core .github/workflows/claude-pr-review.yml: calls it @main; no skill_url (the shared default)',
           'openmrs/openmrs-module-c1 .github/workflows/claude-pr-review.yml: calls it @main; no skill_url (the shared default)',
           'openmrs/openmrs-module-f1 .github/workflows/claude-pr-review.yml: calls it @main; skill_url https://x/flow/SKILL.md',
           'openmrs/openmrs-module-q .github/workflows/claude-pr-review.yml: calls it @ba283b89; no skill_url (the shared default)',
           'openmrs/openmrs-module-r1 .github/workflows/claude-pr-review.yml: calls it @main; no skill_url (the shared default)',
           'openmrs/openmrs-module-r2 .github/workflows/claude-pr-review.yml: calls it @main; skill_url https://x/old/SKILL.md', ''])
    check('github: a thread reply of ours reviews no head, and a file that is not UTF-8 is read, not a fetch error',
          ((got.get('after a reply') or {}).get('head') if isinstance(got.get('after a reply'), dict) else got.get('after a reply'),
           isinstance(lat1, dict) and '2:   String s = "\ufffd";' in lat1['lines'], got.get('no hunk')),
          (A_[:12], True, f'GitHub gave no lines for it; our last review before it was of {A_[:12]}'))
    check('github: a head reviewed only after the item is not one we reviewed; a review body on our head still gets the base\'s commits; '
          'three lines find the code one line alone did not',
          (aft.get('head') if isinstance(aft, dict) else aft, (same.get('on_a_head_we_reviewed'), (same.get('base_commits_between') or {}).get('count')) if isinstance(same, dict) else same,
           isinstance(three, dict) and '1: protected void run() {' in three['lines'] and '2:   if (!helper(KEY,' in three['lines']),
          (A_[:12], (True, 1), True))
    check('github: each item says where it stands against our reviews: none before it, a head we reviewed, our head\'s lines, a file not there, the base moving',
          (got.get('early'), got.get('on our head'), lat.get('head') if isinstance(lat, dict) else lat,
           isinstance(lat, dict) and '2:   int x = compute(z);' in lat['lines'] and lat['best_match'] >= 0.8, got.get('new file'),
           [c['subject'] for c in (reb.get('base_commits_between') or {}).get('first', [])] if isinstance(reb, dict) else reb, b98['our_reviews']),
          ('no review of ours before it', 'on a head we reviewed', A_[:12], True, f"B.java was added after {A_[:12]}, the last head we reviewed before it (GitHub's compare)",
           ['Merge #71'], [{'when': at(150), 'head': A_[:12]}, {'when': at(300), 'head': E_[:12]}, {'when': at(500), 'head': H_[:12]},
                           {'when': at(600), 'head': J_[:12]}, {'when': at(700), 'head': K_[:12]}]))
    check('github: the CI workflow is fetched for the auditor, and the summary counts items on heads we did not review',
          (open(os.path.join(gdir, 'gh', 'ci-workflow.yml')).read().split('\n', 1)[1] if os.path.exists(os.path.join(gdir, 'gh', 'ci-workflow.yml')) else None,
           os.path.exists(os.path.join(gdir, 'github.md')) and '- Of their items, raised on a head none of our earlier reviews covered: 44;' in open(os.path.join(gdir, 'github.md')).read()),
          ('name: claude-pr-review\n', True))
    # trap: a head's file that cannot be read was a stage error on every rerun (a lasting 403); it is a note the judges see
    gd[f'contents/A.java?ref={A_}'] = '__403__'; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    gdir = os.path.join(tmp, 'ghrun-heads-403'); os.makedirs(gdir)
    os.environ['PATH'] = fake + os.pathsep + old; real_sleep, time.sleep = time.sleep, lambda s: None
    try:
        _, nb, errs = github(meta, since, until, gdir)
    except Exception as e:
        nb, errs = None, [repr(e)]
    finally:
        os.environ['PATH'] = old; time.sleep = real_sleep
    b5 = os.path.join(gdir, 'outcomes', 'batch-01.json')
    note = [i.get('code_at_our_last_head') for b in (json.load(open(b5)) if os.path.exists(b5) else []) if b['pr'].endswith('/9998')
            for i in b['their_comments_after_our_first_review'] if i['body'] == 'later line']
    check('github: a head\'s file refused for good (403) is a note in the item, and the stage goes on',
          (errs, [isinstance(n, str) and n.startswith(f'A.java at {A_[:12]}, a head we reviewed before it, could not be read') and 'HTTP 403' in n for n in note]),
          ([], [True]))
    gd[f'contents/A.java?ref={A_}'] = '__502__'; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    gdir = os.path.join(tmp, 'ghrun-heads-502'); os.makedirs(gdir)
    os.environ['PATH'] = fake + os.pathsep + old; real_sleep, time.sleep = time.sleep, lambda s: None
    try:
        _, nb, errs = github(meta, since, until, gdir)
    except Exception as e:
        nb, errs = None, [repr(e)]
    finally:
        os.environ['PATH'] = old; time.sleep = real_sleep
    check('github: a passing failure (502) of a head\'s file stops the stage for a rerun, with no batches written',
          (nb, any('HTTP 502' in e for e in errs), os.path.exists(os.path.join(gdir, 'outcomes'))), (0, True, False))
    gd[f'contents/A.java?ref={A_}'] = 'class A {\n  int x = compute(z);\n}\n'; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    # trap: a base branch deleted since is a note; the stage must not stop on every rerun
    gd.update({'pulls/9997': {**pr, 'base': {'ref': 'gone'}},
               'pulls/9997/reviews': [{'id': 1, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(150), 'commit_id': A_, 'body': 'x'},
                                      {'id': 3, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(180), 'commit_id': A_, 'body': 'y'},
                                      {'id': 2, 'user': {'login': 'maint'}, 'state': 'CHANGES_REQUESTED', 'submitted_at': at(200), 'commit_id': A_, 'body': 'gone base'}],
               'pulls/9997/comments': [], 'issues/9997/comments': []})
    json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    flip = [f'contents/S.java?ref={A2}', f'contents/S.java?ref={E2}', f'compare/{A_}...{B_}', 'repos/openmrs/openmrs-core/commits']
    kept = {k: gd[k] for k in flip}; gdir = os.path.join(tmp, 'ghrun-lasting'); os.makedirs(gdir); lruns = []
    os.environ['PATH'] = fake + os.pathsep + old; real_sleep, time.sleep = time.sleep, lambda s: None
    try:
        for answer in ('__403__', '__502__'):
            gd.update({k: answer for k in flip}); json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
            try:
                errs_ = github(meta, since, until, gdir)[2]
            except Exception as e:
                errs_ = [repr(e)]
            bp_ = os.path.join(gdir, 'outcomes', 'batch-01.json')
            st = sorted(json.dumps(i.get('code_at_our_last_head'), sort_keys=True) for b in (json.load(open(bp_)) if os.path.exists(bp_) else [])
                        for i in b['their_comments_after_our_first_review'])
            lruns.append((errs_, st))
    finally:
        os.environ['PATH'] = old; time.sleep = real_sleep
        gd.update(kept); json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    check('github: a lasting refusal of a head\'s file, a compare or a base list is kept, so a rerun meeting a passing failure '
          'of the same fetch goes on with the same standings',
          ([r[0] for r in lruns], len(lruns) == 2 and bool(lruns[0][1]) and lruns[0][1] == lruns[1][1],
           any('could not be read' in x for x in (lruns[0][1] if lruns else []))), ([[], []], True, True))
    json.dump({'openmrs/openmrs-module-x/9997': at(0)}, open(CARRIED, 'w'))
    gdir = os.path.join(tmp, 'ghrun-gone'); os.makedirs(gdir); open(os.path.join(tmp, 'gh-calls.log'), 'w').close()
    os.environ['PATH'] = fake + os.pathsep + old
    try:
        _, nb, errs = github(meta, since, until, gdir)
    except Exception as e:
        nb, errs = None, [repr(e)]
    finally:
        os.environ['PATH'] = old
    gp = os.path.join(gdir, 'outcomes', 'batch-01.json')
    gone = [i.get('code_at_our_last_head') for b in (json.load(open(gp)) if os.path.exists(gp) else []) if b['pr'].endswith('/9997')
            for i in b['their_comments_after_our_first_review']]
    gq = [urllib.parse.parse_qs(urllib.parse.urlsplit(json.loads(x)[-1]).query) for x in open(os.path.join(tmp, 'gh-calls.log'))
          if json.loads(x)[-1].startswith('repos/openmrs/openmrs-module-x/commits?')]
    gd.update({'pulls/9996': {**pr, 'base': {'ref': 'gone2'}}, 'pulls/9996/comments': [], 'issues/9996/comments': [],
               'pulls/9996/reviews': [{'id': 1, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(150), 'commit_id': A_, 'body': 'x'},
                                      {'id': 2, 'user': {'login': 'maint'}, 'state': 'CHANGES_REQUESTED', 'submitted_at': at(200), 'commit_id': A_, 'body': 'gone base 422'}],
               'repos/openmrs/openmrs-module-y/commits': '__422__'})
    json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    json.dump({'openmrs/openmrs-module-y/9996': at(0)}, open(CARRIED, 'w'))
    g422 = os.path.join(tmp, 'ghrun-gone422'); os.makedirs(g422)
    os.environ['PATH'] = fake + os.pathsep + old
    try:
        _, _, errs422 = github(meta, since, until, g422)
    except Exception as e:
        errs422 = [repr(e)]
    finally:
        os.environ['PATH'] = old
    gp4 = os.path.join(g422, 'outcomes', 'batch-01.json')
    gone422 = [i.get('code_at_our_last_head') for b in (json.load(open(gp4)) if os.path.exists(gp4) else []) if b['pr'].endswith('/9996')
               for i in b['their_comments_after_our_first_review']]
    gd.update({'pulls/9995': {**pr, 'base': {'ref': 'main'}}, 'pulls/9995/comments': [], 'issues/9995/comments': [],
               'pulls/9995/reviews': [{'id': 1, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': at(150), 'commit_id': A_, 'body': 'x'},
                                      {'id': 2, 'user': {'login': 'maint'}, 'state': 'CHANGES_REQUESTED', 'submitted_at': at(200), 'commit_id': A_, 'body': 'base 502'}],
               'repos/openmrs/openmrs-module-z/commits': '__403__'})
    json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    json.dump({'openmrs/openmrs-module-z/9995': at(0)}, open(CARRIED, 'w'))
    g502 = os.path.join(tmp, 'ghrun-base502'); os.makedirs(g502)
    os.environ['PATH'] = fake + os.pathsep + old; real_sleep, time.sleep = time.sleep, lambda s: None
    try:
        _, _, errs502 = github(meta, since, until, g502)
    except Exception as e:
        errs502 = [repr(e)]
    finally:
        os.environ['PATH'] = old; time.sleep = real_sleep
    gp5 = os.path.join(g502, 'outcomes', 'batch-01.json')
    b502 = [i.get('code_at_our_last_head') for b in (json.load(open(gp5)) if os.path.exists(gp5) else []) if b['pr'].endswith('/9995')
            for i in b['their_comments_after_our_first_review']]
    check('github: a base list refused for good (403) is a note, and the stage goes on',
          (errs502, [(g.get('base_commits_between') or '')[:44] if isinstance(g, dict) else g for g in b502]),
          ([], ['the commits on base branch main could not be']))
    gd['repos/openmrs/openmrs-module-z/commits'] = '__502__'; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    g502b = os.path.join(tmp, 'ghrun-base502b'); os.makedirs(g502b)
    os.environ['PATH'] = fake + os.pathsep + old; real_sleep, time.sleep = time.sleep, lambda s: None
    try:
        _, nb502, errs502b = github(meta, since, until, g502b)
    except Exception as e:
        nb502, errs502b = None, [repr(e)]
    finally:
        os.environ['PATH'] = old; time.sleep = real_sleep
    check('github: a passing failure (502) of a base list stops the stage for a rerun', (nb502, any('HTTP 502' in e for e in errs502b)), (0, True))
    # trap: anything else at_our_head raises stops the stage for a rerun, never a batch with the item's standing missing
    gd.update({'pulls/9994': {**pr, 'base': {'ref': 'main'}}, 'issues/9994/comments': [],
               'pulls/9994/reviews': [{'id': 1, 'user': {'login': 'tester'}, 'state': 'COMMENTED', 'submitted_at': 'not a time', 'commit_id': A_, 'body': 'x'}],
               'pulls/9994/comments': [mk(31, 200, B_, 'A.java', '@@ -1 +1,2 @@\n+int x = compute(y);', 'odd review time')]})
    json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    json.dump({'openmrs/openmrs-module-w/9994': at(0)}, open(CARRIED, 'w'))
    godd = os.path.join(tmp, 'ghrun-odd'); os.makedirs(godd)
    os.environ['PATH'] = fake + os.pathsep + old
    try:
        _, nodd, errsodd = github(meta, since, until, godd)
    except Exception as e:
        nodd, errsodd = None, [repr(e)]
    finally:
        os.environ['PATH'] = old
    check('github: an error the stage did not foresee stops it for a rerun, with no batches written',
          (nodd, [e.split(':')[0] for e in errsodd], os.path.exists(os.path.join(godd, 'outcomes'))), (0, ['openmrs/openmrs-module-w/9994'], False))
    json.dump({'openmrs/openmrs-module-y/9996': at(0)}, open(CARRIED, 'w'))
    check('github: a base branch answering 422 is read as not found too', (errs422, [(g or {}).get('base_commits_between') if isinstance(g, dict) else g for g in gone422]),
          ([], ['base branch gone2 not found']))
    json.dump({'openmrs/openmrs-module-x/9997': at(0)}, open(CARRIED, 'w'))
    check('github: a base branch deleted since is a note, not a fetch error, and its window starts at our last review before the item',
          (errs, [(g or {}).get('base_commits_between') if isinstance(g, dict) else g for g in gone], [q.get('since') for q in gq]),
          ([], ['base branch gone not found'], [[at(180)]]))
    # trap: a failed workflow fetch left an empty file, and the rerun skipped the fetch and gave the auditor nothing
    wkey = 'repos/openmrs/openmrs-contrib-gha-workflows/contents/.github/workflows/claude-pr-review.yml'
    gd[wkey] = '__502__'; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    gdir = os.path.join(tmp, 'ghrun-wf502'); os.makedirs(gdir); runs = []
    os.environ['PATH'] = fake + os.pathsep + old; real_sleep, time.sleep = time.sleep, lambda s: None
    try:
        for _ in range(2):
            try:
                runs.append((github(meta, since, until, gdir)[2], os.path.exists(os.path.join(gdir, 'gh', 'ci-workflow.yml'))))
            except Exception as e:
                runs.append(([repr(e)], None))
    finally:
        os.environ['PATH'] = old; time.sleep = real_sleep
    check('github: a failed workflow fetch leaves no file, so the rerun fetches it again and fails again',
          [(any('claude-pr-review.yml' in e and 'HTTP 502' in e for e in errs), left) for errs, left in runs], [(True, False), (True, False)])
    gd[wkey] = '__403__'; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    gdir = os.path.join(tmp, 'ghrun-wf403'); os.makedirs(gdir)
    os.environ['PATH'] = fake + os.pathsep + old
    try:
        ew = github(meta, since, until, gdir)[2]
    except Exception as e:
        ew = [repr(e)]
    finally:
        os.environ['PATH'] = old
    wfp = os.path.join(gdir, 'gh', 'ci-workflow.yml')
    check('github: a lasting failure (403) of the workflow is written down for the auditor, and the stage goes on',
          (ew, open(wfp).read().split(' could not be read')[0][-20:] if os.path.exists(wfp) else None), ([], 'claude-pr-review.yml'))
    gd[wkey] = '__502__'; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    os.environ['PATH'] = fake + os.pathsep + old; real_sleep, time.sleep = time.sleep, lambda s: None
    try:
        rk = github(meta, since, until, gdir)[2]
    except Exception as e:
        rk = [repr(e)]
    finally:
        os.environ['PATH'] = old; time.sleep = real_sleep
    check('github: a rerun whose retry of the workflow note meets a passing failure keeps the note and goes on',
          (rk, ' could not be read at ' in open(wfp).readline() if os.path.exists(wfp) else None), ([], True))
    gd[wkey] = 'name: claude-pr-review\n'; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    os.environ['PATH'] = fake + os.pathsep + old
    try:
        rr = github(meta, since, until, gdir)[2]
    except Exception as e:
        rr = [repr(e)]
    finally:
        os.environ['PATH'] = old
    check('github: a rerun fetches again a workflow it wrote down as unreadable, since the cause may be gone',
          (rr, open(wfp).readline().split(' as GitHub served it')[0][-20:] if os.path.exists(wfp) else None), ([], 'claude-pr-review.yml'))
    # trap: a failed caller search was written down and never fetched again
    good = gd['search/code']; gd['search/code'] = '__502__'; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    gdir = os.path.join(tmp, 'ghrun-callers'); os.makedirs(gdir); seen = []; cerrs = []
    os.environ['PATH'] = fake + os.pathsep + old; real_sleep, time.sleep = time.sleep, lambda s: None
    try:
        for fix in (False, True):
            if fix:
                gd['search/code'] = good; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
            try:
                cerrs.append(github(meta, since, until, gdir)[2])
            except Exception as e:
                seen.append(repr(e)); continue
            cp = os.path.join(gdir, 'gh', 'ci-callers.txt')
            seen.append(open(cp).read().split('\n')[0][:40] if os.path.exists(cp) else None)
    finally:
        os.environ['PATH'] = old; time.sleep = real_sleep
    check('github: a passing failure (502) of the caller search stops the stage, and the rerun fetches it',
          (seen, [any('callers' in e and 'HTTP 502' in e for e in x) for x in cerrs]), ([None, '# callers of openmrs/openmrs-contrib-gha'], [True, False]))
    gd['search/code'] = '__403__'; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    gdir = os.path.join(tmp, 'ghrun-callers403'); os.makedirs(gdir)
    os.environ['PATH'] = fake + os.pathsep + old
    try:
        e403 = github(meta, since, until, gdir)[2]
    except Exception as e:
        e403 = [repr(e)]
    finally:
        os.environ['PATH'] = old
    cp = os.path.join(gdir, 'gh', 'ci-callers.txt')
    check('github: a lasting failure (403) of the caller search is written down, and the stage goes on',
          (e403, open(cp).read()[:42] if os.path.exists(cp) else None), ([], '# the callers of openmrs/openmrs-contrib-g'))
    gd['search/code'] = '__502__'; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    os.environ['PATH'] = fake + os.pathsep + old; real_sleep, time.sleep = time.sleep, lambda s: None
    try:
        ck_ = github(meta, since, until, gdir)[2]
    except Exception as e:
        ck_ = [repr(e)]
    finally:
        os.environ['PATH'] = old; time.sleep = real_sleep
    check('github: a rerun whose retry of the callers note meets a passing failure keeps the note and goes on',
          (ck_, open(cp).read()[:42] if os.path.exists(cp) else None), ([], '# the callers of openmrs/openmrs-contrib-g'))
    ckey = 'repos/openmrs/openmrs-core/contents/.github/workflows/claude-pr-review.yml'; ckeep = gd[ckey]
    gd['search/code'] = good; gd[ckey] = '__502__'; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    os.environ['PATH'] = fake + os.pathsep + old; real_sleep, time.sleep = time.sleep, lambda s: None
    try:
        cf_ = github(meta, since, until, gdir)[2]
    except Exception as e:
        cf_ = [repr(e)]
    finally:
        os.environ['PATH'] = old; time.sleep = real_sleep
    check('github: a rerun whose retry of the callers note meets a passing failure of one caller\'s file keeps the note',
          (cf_, open(cp).read()[:42] if os.path.exists(cp) else None), ([], '# the callers of openmrs/openmrs-contrib-g'))
    gd[ckey] = ckeep; gd['search/code'] = good; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    os.environ['PATH'] = fake + os.pathsep + old
    try:
        r403 = github(meta, since, until, gdir)[2]
    except Exception as e:
        r403 = [repr(e)]
    finally:
        os.environ['PATH'] = old
    check('github: a rerun searches again for callers it wrote down as not checked',
          (r403, open(cp).readline()[:13] if os.path.exists(cp) else None), ([], '# callers of '))
    # an incomplete search is said so and searched again on a rerun; a second page is read
    one = {'repository': {'full_name': 'openmrs/openmrs-core'}, 'path': '.github/workflows/claude-pr-review.yml'}
    two = {'repository': {'full_name': 'openmrs/openmrs-module-q'}, 'path': '.github/workflows/claude-pr-review.yml'}
    gd['search/code'] = {'total_count': 1, 'incomplete_results': True, 'items': [one]}; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    gdir = os.path.join(tmp, 'ghrun-callers-partial'); os.makedirs(gdir); cp = os.path.join(gdir, 'gh', 'ci-callers.txt'); heads_ = []
    os.environ['PATH'] = fake + os.pathsep + old
    try:
        for fix in (False, True):
            if fix:
                q2 = urllib.parse.urlencode({'q': 'claude-pr-review.yml in:file org:openmrs path:.github/workflows', 'per_page': 100, 'page': 2})
                gd['search/code'] = {'total_count': 2, 'items': [one]}; gd['search/code?' + q2] = {'total_count': 2, 'items': [two]}
                json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
            try:
                github(meta, since, until, gdir)
            except Exception as e:
                heads_.append(repr(e)); continue
            t_ = open(cp).read() if os.path.exists(cp) else ''
            heads_.append(('search was incomplete' in t_.split('\n')[0], len([x for x in t_.split('\n')[1:] if x])))
    finally:
        os.environ['PATH'] = old
    check('github: an incomplete caller search is said so and searched again on a rerun, which reads the second page',
          heads_, [(True, 1), (False, 2)])
    gd['search/code'] = {'total_count': 3, 'items': [one]}; gd['search/code?' + q2] = {'total_count': 3, 'items': []}
    json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    gdir = os.path.join(tmp, 'ghrun-callers-short'); os.makedirs(gdir); cp = os.path.join(gdir, 'gh', 'ci-callers.txt')
    os.environ['PATH'] = fake + os.pathsep + old
    try:
        github(meta, since, until, gdir)
    except Exception as e:
        print('callers-short:', repr(e))
    finally:
        os.environ['PATH'] = old
    check('github: a caller search that serves fewer files than it counted says so',
          open(cp).readline().rstrip('\n').endswith('; it counted 3 files and served 1') if os.path.exists(cp) else None, True)
    gd['search/code'] = good; gd.pop('search/code?' + q2, None); json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    ck = 'repos/openmrs/openmrs-core/contents/.github/workflows/claude-pr-review.yml'; keep = gd[ck]; gd[ck] = '__502__'
    json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    gdir = os.path.join(tmp, 'ghrun-caller502'); os.makedirs(gdir)
    os.environ['PATH'] = fake + os.pathsep + old; real_sleep, time.sleep = time.sleep, lambda s: None
    try:
        e502 = github(meta, since, until, gdir)[2]
    except Exception as e:
        e502 = [repr(e)]
    finally:
        os.environ['PATH'] = old; time.sleep = real_sleep
    check('github: a passing failure (502) of one caller\'s workflow file stops the stage, with no list written',
          (any('openmrs/openmrs-core .github/workflows' in e and 'HTTP 502' in e for e in e502), os.path.exists(os.path.join(gdir, 'gh', 'ci-callers.txt'))),
          (True, False))
    gd[ck] = keep; json.dump(gd, open(os.path.join(tmp, 'gh.json'), 'w'))
    os.remove(CARRIED)
    # trap: without gh the run must stop with a message, not a traceback
    os.environ['PATH'] = os.path.join(tmp, 'no-such-bin')
    try:
        github(meta, since, until, os.path.join(tmp, 'ghrun-nogh')); got = 'returned'
    except SystemExit as e:
        got = str(e)
    except Exception as e:
        got = repr(e)
    finally:
        os.environ['PATH'] = old
    check('github: no gh stops the run with a message', 'gh api user` failed' in got, True)
    # trap: a launch after the window's end belongs to the next run
    check('launch time: the first launch inside the window', launch_ts({'launches': [{'ts': at(-7200)}, {'ts': at(100)}, {'ts': at(9000)}]}, since, until), at(100))
    check('launch time: a launch after the window is not this one\'s', launch_ts({'launches': [{'ts': at(-7200)}, {'ts': at(9000)}]}, since, until), at(-7200))
    # trap: a memory changed after the window's end belongs to the next run
    mem = os.path.join(fold, 'memory'); os.makedirs(mem)
    for name, when in (('before', -7200), ('inside', 100), ('after', 9000)):
        p = os.path.join(mem, f'feedback_review_{name}.md')
        open(p, 'w').write(f'---\nname: r-{name}\ndescription: "a review lesson, {name}"\n---\nbody\n')
        os.utime(p, (t0.timestamp() + when,) * 2)
    check('memories: only those changed inside the window', memories(since, until, os.path.join(tmp, 'mem'))[0], 1)
    # trap: REVIEWISH alone kept every build and tooling lesson from the readers; a backfill reaches one older than the window
    for name, desc, when in (('probes-write-to-dot-openmrs.md', 'a probe that loads core logging writes to ~/.OpenMRS', 100),
                             ('feedback_wait_loops_must_detect_not_started.md', 'a readiness wait must fail fast', 100),
                             ('feedback_no_medical_knowledge.md', 'keep the algorithm domain-agnostic', 100),
                             ('apple-git-grep-ignores-backslash-b.md', 'git grep -E with a word boundary matches nothing', -86400 * 30)):
        p = os.path.join(mem, name)
        open(p, 'w').write(f'---\nname: {name[:-3]}\ndescription: "{desc}"\n---\nbody\n')
        os.utime(p, (t0.timestamp() + when,) * 2)
    check('memories: a build or tooling lesson is read, a product one is not', memories(since, until, os.path.join(tmp, 'mem2'))[0], 3)
    check('memories: a backfill reaches lessons older than the window', memories(since - dt.timedelta(days=60), until, os.path.join(tmp, 'mem3'))[0], 5)
    day = dt.timedelta(days=1)
    check('memory scope: the window, a backfill, and a later start, each in its own words',
          ("during this run's window" in memory_scope(since, since, until), 'backfill' in memory_scope(since - day, since, until),
           memory_scope(since + day, since, until)), (True, True, f'changed between {iso(since + day)[:10]} and {iso(until)[:10]}'))
    # challenges: one after a pick and one opening a session; a compaction summary, a replay and a status question are none
    chd = os.path.join(PROJECTS, '-Users-x-Projects-openmrs-chartsearchai'); os.makedirs(chd)
    U = lambda ts, c: json.dumps({'type': 'user', 'timestamp': ts, 'message': {'content': c}})
    A = lambda ts, c: json.dumps({'type': 'assistant', 'timestamp': ts, 'message': {'content': [{'type': 'text', 'text': c}]}})
    open(os.path.join(chd, 'eeeeeeee-0000.jsonl'), 'w').write('\n'.join([
        U(at(200), 'What should we fix next?'), A(at(210), 'Fix A.'),
        U(at(220), 'is that the best and most generic fix? https://github.com/openmrs/openmrs-core/pull/4242'), A(at(230), 'No, it is not proven yet.'),
        U(at(240), 'This session is being continued from a previous conversation. Are you sure it held?'),
        U(at(250), 'how far?'), A(at(260), 'Halfway.')]) + '\n')
    open(os.path.join(chd, 'ffffffff-0000.jsonl'), 'w').write(U(at(300), 'Are you sure there is nothing to improve here?') + '\n' + A(at(310), 'Checking.') + '\n')
    for fd in ('-private-tmp-replay', '-Users-x--claude-blind-runs-2026-11-20-r-work', '-Users-x--claude-pipeline-worktrees-o-r-1',
               '-Users-x--claude-pr-review-mining-2026-01-01-final-machinery'):  # the machinery brief quotes "are you sure"
        os.makedirs(os.path.join(PROJECTS, fd))
        open(os.path.join(PROJECTS, fd, 'gggggggg-0000.jsonl'), 'w').write(U(at(400), 'Are you sure?') + '\n')
    cpath = os.path.join(tmp, 'challenges.md'); got = challenges(since, until, cpath); ctext = open(cpath).read()
    check('challenges: every owner session but replays and briefs (blind runs, pipeline, this script\'s agents), after a pick or opening one', got, (2, 1))
    check('challenges: a PR link is masked, the reply opening kept', ('pull/4242' in ctext, '"No, it is not proven yet."' in ctext), (False, True))
    # trap: an agent given its own log beside its inputs reads it; and it must run with read-only tools only
    fakec = os.path.join(tmp, 'cbin'); os.makedirs(fakec)
    open(os.path.join(fakec, 'claude'), 'w').write('#!' + sys.executable + '\nimport json, os, sys\n'
        'json.dump({"argv": sys.argv[1:], "cwd": sorted(os.listdir("."))}, open(' + repr(os.path.join(tmp, 'claude-call.json')) + ', "w"))\n'
        'print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "R" * 300}]}}))\n'
        'print(json.dumps({"type": "result", "subtype": "success", "total_cost_usd": 0.01, "session_id": "s"}))\n')
    os.chmod(os.path.join(fakec, 'claude'), 0o755)
    ad = stage(os.path.join(tmp, 'agentrun', 'r01'), {'chunk.txt': 'text'})
    os.environ['PATH'] = fakec + os.pathsep + old
    try:
        status = run_agent(ad, 'the brief', None)[1]
    finally:
        os.environ['PATH'] = old
    call = json.load(open(os.path.join(tmp, 'claude-call.json'))); al = call['argv']
    check('an agent sees only its inputs, runs read-only, and its report is kept',
          (status, call['cwd'], al[al.index('--allowedTools') + 1:al.index('--disallowedTools')], '--dangerously-skip-permissions' in al,
           os.path.exists(os.path.join(ad, 'report.md')), sorted(os.listdir(ad + '.log')) if os.path.isdir(ad + '.log') else None),
          ('success', ['chunk.txt'], READ_ONLY, False, True, ['BRIEF.md', 'err.txt', 'out.jsonl']))
    # the driver end to end, each agent stubbed: what reaches the mergers, and when the watermark moves
    SKILLS, LESSONS, HOME = os.path.join(tmp, 'skills'), os.path.join(tmp, 'lessons'), tmp
    for f, body in (('pr-review/SKILL.md', '---\nversion: 9.9.9\n---\nReview.\n'), ('pr-review/posting.md', 'Post.\n'), ('skill-retro/SKILL.md', 'Retro.\n')):
        os.makedirs(os.path.dirname(os.path.join(SKILLS, f)), exist_ok=True); open(os.path.join(SKILLS, f), 'w').write(body)
    os.makedirs(LESSONS)
    open(os.path.join(LESSONS, 'REJECTED.md'), 'w').write('## 2026-01-01 (owner-directed: pr-review)\n\n**Rejected or parked:**\n'
                                                           + ''.join(f'- Item {w}: parked.\n' for w in ('one', 'two', 'three', 'four', 'five', 'six'))
                                                           + '\n## 2026-01-02 (owner-directed: harden\'s gate sentences)\n\n**Rejected:**\n- Harden item: rejected.\n'
                                                           + '\n## 2026-01-03 (addendum, owner-directed: the replay above)\n\nThe pr-review replay.\n'
                                                           + 'Filler.\n' * 7 + '**Rejected:**\n- Replay item: rejected.\n')
    for name, when in (('before', -7200), ('inside', 100), ('after', 10 ** 8)):
        p = os.path.join(LESSONS, f'2026-01-01-pr-review-{name}.md'); open(p, 'w').write(name)
        os.utime(p, (t0.timestamp() + when,) * 2)
    repo, bare = os.path.join(tmp, 'repo'), os.path.join(tmp, 'origin.git')
    genv = {**os.environ, 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1'}
    git = lambda *a: subprocess.run(['git', *a], env=genv, check=True, capture_output=True)
    git('init', '-q', '--bare', '-b', 'main', bare); git('clone', '-q', bare, repo)
    os.makedirs(os.path.join(repo, '.claude', 'skills', 'pr-review'))
    open(os.path.join(repo, '.claude', 'skills', 'pr-review', 'SKILL.md'), 'w').write('Run the refuter first.\n')
    git('-C', repo, 'add', '.'); git('-C', repo, '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-qm', 'one')
    git('-C', repo, 'push', '-q', 'origin', 'main')
    calls, fail_agents, real_run_agent, briefs = [], [], run_agent, {}

    def stub(d, brief, model, allow=None):
        calls.append((os.path.relpath(d, MINE_ROOT), allow or READ_ONLY))
        briefs[d] = brief
        if any(d.endswith(x) for x in fail_agents):
            return d, 'error: stubbed', 0.0
        open(os.path.join(d, 'report.md'), 'w').write('stub report ' + 'x' * 300)
        return d, 'success', 0.0
    run_agent = stub

    stops = []

    def drive(*argv, stop=False):
        sys.argv = ['mine.py', '--repo', repo, *argv]; buf = io.StringIO()
        os.environ['PATH'] = fake + os.pathsep + old
        try:
            with contextlib.redirect_stdout(buf):
                main()
        except SystemExit as e:
            stops.append(str(e))
            if not stop:
                check('the driver runs: ' + ' '.join(argv), str(e), '(no exit)')
        finally:
            os.environ['PATH'] = old
        return buf.getvalue()
    shutil.rmtree(MINE_ROOT); os.makedirs(MINE_ROOT); open(WATERMARK, 'w').write(iso(since) + '\n')
    rd0 = lambda p: open(p).read() if p and os.path.exists(p) else ''
    said = drive('--no-github')
    run1 = re.search(r'output (\S+)', said)
    wf1 = os.path.join(run1.group(1), 'aux', 'audit', 'ci-workflow.yml') if run1 else ''
    check('without the github stage the auditor is told the CI workflow and its callers were not fetched',
          (rd0(wf1).endswith('was not fetched: this run skipped the GitHub stage\n'), rd0(wf1.replace('ci-workflow.yml', 'ci-callers.txt')).startswith('# the callers were not checked')),
          (True, True))
    check('--no-github keeps the watermark and carries nothing', (open(WATERMARK).read().strip(), os.path.exists(CARRIED), 'watermark unchanged: --no-github' in said), (iso(since), False, True))
    D1, D2 = (os.path.join(sorted(glob.glob(os.path.join(MINE_ROOT, '20*')))[0], 'final', x) for x in ('skill-text', 'machinery'))
    rd = lambda p: open(p).read() if os.path.exists(p) else ''
    check('no agent gets a shell, the skill-text merger included', [c for c, a in calls if any('Bash' in x for x in a)], [])
    check('both mergers get the ledger', [os.path.exists(os.path.join(x, 'killed.md')) for x in (D1, D2)], [True, True])
    check('an item six lines under a rejection heading reaches the mergers', 'Item six' in rd(os.path.join(D2, 'killed.md')), True)
    check('the ledger: an owner-directed section about another skill is left out, a pr-review addendum kept',
          ('Harden item' in rd(os.path.join(D2, 'killed.md')), 'Replay item' in rd(os.path.join(D2, 'killed.md'))), (False, True))
    check('the skill-text merger gets every change to the skill', '+Run the refuter first.' in rd(os.path.join(D1, 'pr-review-history-full.txt')), True)
    check('run records: only those written inside the window', sorted(os.listdir(os.path.join(D1, 'runrecords'))) if os.path.isdir(os.path.join(D1, 'runrecords')) else None, ['2026-01-01-pr-review-inside.md'])
    said = drive()
    run2 = re.search(r'output (\S+)', said)
    check('with the github stage the auditor gets the workflow GitHub served and its callers',
          ('name: claude-pr-review' in rd0(os.path.join(run2.group(1), 'aux', 'audit', 'ci-workflow.yml') if run2 else ''),
           'calls it @ba283b89; skill_url ${{ vars.SKILL_URL }}' in rd0(os.path.join(run2.group(1), 'aux', 'audit', 'ci-callers.txt') if run2 else '')),
          (True, True))
    check('a complete run with outcomes moves the watermark and carries its open PRs',
          (open(WATERMARK).read().strip() != iso(since), 'openmrs/openmrs-core/9999' in (json.load(open(CARRIED)) if os.path.exists(CARRIED) else {})), (True, True))
    said = drive()
    check('an empty window leaves no run folder to resume', (len(glob.glob(os.path.join(MINE_ROOT, '20*'))), 'nothing mined' in said), (2, True))
    keep = os.path.join(tmp, 'keep'); os.makedirs(keep); open(os.path.join(keep, 'notes.txt'), 'w').write('kept')
    drive('--since', '2020-01-01T00:00:00Z', '--until', '2020-01-02T00:00:00Z', '--out', keep)
    check('an empty window keeps what else its --out folder held', sorted(os.listdir(keep)) if os.path.isdir(keep) else None, ['notes.txt'])
    # trap: a re-mine without --out gets a new folder each time, so the hint must name the folder
    fail_agents.append('aux/audit')
    said = drive('--since', iso(since), '--no-github')
    hint = re.search(r'rerun with --out (\S+)', said)
    fail_agents.clear()
    said2 = drive('--out', hint.group(1), '--no-github') if hint else ''
    check('a stopped re-mine names its folder, and rerunning with it resumes its window',
          (bool(hint), said2.split('\n')[0] == said.split('\n')[0], 'Failures' in said2), (True, True, False))
    # trap: run A stops, run B (--out, from the same watermark) completes and moves it; A resumed must not move it back
    open(WATERMARK, 'w').write(iso(since) + '\n')
    fail_agents.append('aux/audit')
    a_out = re.search(r'output (\S+)', drive()).group(1)
    fail_agents.clear()
    w = json.load(open(os.path.join(a_out, 'window.json'))); w['until'] = at(6000); json.dump(w, open(os.path.join(a_out, 'window.json'), 'w'))
    drive('--out', os.path.join(tmp, 'runB'))
    moved = open(WATERMARK).read().strip()
    said = drive()
    check('a resumed run never moves the watermark back', (moved != iso(since), open(WATERMARK).read().strip() == moved, 'another run moved it' in said), (True, True, True))
    # trap: a stage that stops a re-mine must name the folder to resume
    os.environ['FAKE_GH_NO_LOGIN'] = '1'
    said = drive('--since', iso(since), stop=True)
    del os.environ['FAKE_GH_NO_LOGIN']
    check('a stage that stops a re-mine names the folder to resume', ('gave no login' in stops[-1], 'rerun with --out ' + re.search(r'output (\S+)', said).group(1) in stops[-1]), (True, True))
    # trap: a backfill that stopped before its memories stage, resumed as its hint says, dropped the backfill and still moved
    # the watermark; its briefs called the older memories changed since the last run; its memory readers lacked recipes.md
    open(WATERMARK, 'w').write(iso(since) + '\n')
    os.environ['FAKE_GH_NO_LOGIN'] = '1'
    bf = re.search(r'output (\S+)', drive('--memories-since', '1970-01-01', stop=True)).group(1)
    del os.environ['FAKE_GH_NO_LOGIN']
    n = re.search(r'memories changed (\d+)', drive('--out', bf))
    mb = lambda run, who: briefs.get(os.path.join(run, *who.split('/')), '')
    check('a resumed backfill reads the memories older than its window, its briefs say so, and its memory readers get recipes.md',
          (int(n.group(1)) if n else None, 'one-time backfill' in mb(bf, 'aux/memories-01'), 'one-time backfill' in mb(bf, 'final/machinery'),
           os.path.exists(os.path.join(bf, 'aux', 'memories-01', 'recipes.md'))), (6, True, True, True))
    plain = [b for d, b in briefs.items() if d.endswith(os.path.join('aux', 'memories-01')) and os.path.dirname(os.path.dirname(d)) != bf]
    check('a run without a backfill says its memories are its window\'s', (bool(plain), all("during this run's window" in b and 'backfill' not in b for b in plain)), (True, True))
    drive('--out', bf, '--memories-since', '2020-01-01', stop=True)
    check('a resume given another --memories-since after its memories were read stops', 'read its memories from 1970-01-01' in stops[-1], True)
    # trap: a run started without a backfill and stopped before its memories stage must still take one on resume, not stop
    open(WATERMARK, 'w').write(iso(since) + '\n')
    os.environ['FAKE_GH_NO_LOGIN'] = '1'
    late = re.search(r'output (\S+)', drive(stop=True)).group(1)
    del os.environ['FAKE_GH_NO_LOGIN']
    n = re.search(r'memories changed (\d+)', drive('--out', late, '--memories-since', '1970-01-01'))
    check('a run stopped before its memories stage takes a backfill on resume, and keeps it for the next',
          (int(n.group(1)) if n else None, json.load(open(os.path.join(late, 'window.json'))).get('memories_since')), (6, '1970-01-01T00:00:00Z'))
    run_agent = real_run_agent
    shutil.rmtree(tmp)
    print('self-test', 'passed' if ok else 'FAILED')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
