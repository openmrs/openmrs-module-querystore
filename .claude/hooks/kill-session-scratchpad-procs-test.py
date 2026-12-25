#!/usr/bin/env python3
"""Checks for kill-session-scratchpad-procs.sh, run on real processes: python3 -I kill-session-scratchpad-procs-test.py
[HOOK]. Each case starts throwaway processes whose command lines name a scratchpad under a temporary folder, runs the
hook with a SessionEnd input, and looks at which are still running. Exit 0 when every check passes."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid

HOOK = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                          "kill-session-scratchpad-procs.sh")
PY = sys.executable  # a homebrew or framework python shows its environment to ps -E; /usr/bin/perl does not
# the binary this python runs as: a framework python's bin/python3 starts it anew and drops a renamed argv[0]
REAL = subprocess.run(["ps", "-ww", "-o", "comm=", "-p", str(os.getpid())], capture_output=True, text=True,
                      check=True).stdout.strip()
base = os.path.realpath(tempfile.mkdtemp(prefix="ksp-", dir="/tmp"))  # /private/tmp/..., where scratchpads are
alias = base[len("/private"):] if base.startswith("/private/") else None  # the same folder without /private
log = os.path.join(base, "logs", "ksp.log")
started = []
SLEEP = "import time; time.sleep(120)"
CODES = {"sleep": SLEEP,
         "stubborn": "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(120)",
         # on SIGTERM it becomes, under the same pid, a process whose command line names no scratchpad
         "becomes": "import os, signal, sys, time; signal.signal(signal.SIGTERM, lambda *_: os.execv(sys.executable, "
                    f"[sys.executable, '-I', '-c', {SLEEP!r}])); time.sleep(120)"}


def proc(path, sid=None, prog="python", extra=(), code="sleep", argv0=None, script=None):
    """A process that sleeps with `path` in its command line, and CLAUDE_CODE_SESSION_ID=sid in its environment: a
    python running CODES[code] (named argv0 when given, or running the file `script`), or /usr/bin/perl."""
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
    if sid:
        env["CLAUDE_CODE_SESSION_ID"] = sid
    if prog == "perl":
        argv = ["/usr/bin/perl", "-e", "sleep 120", path, *extra]
    elif script:
        argv = [PY, "-I", script, path, *extra]
    else:
        argv = [argv0 or PY, "-I", "-c", CODES[code], path, *extra]
    p = subprocess.Popen(argv, executable=REAL if argv0 else None, env=env, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    started.append(p)
    return p


def settle(ps):
    """Wait until each process's command line shows in ps, so the hook cannot run before it exists as itself."""
    end = time.monotonic() + 10
    while time.monotonic() < end:
        out = subprocess.run(["ps", "-ww", "-o", "command=", "-p", ",".join(str(p.pid) for p in ps)],
                             capture_output=True, text=True).stdout
        if out.count("scratchpad") >= len(ps):
            return
        time.sleep(0.05)


def hook(sid, reason, entrypoint=None, scratchpad=None, **over):
    """Run the hook as a session with that CLAUDE_CODE_ENTRYPOINT ends: cli interactive, sdk-cli headless, None unset;
    `scratchpad` is the input's scratchpad_dir, which an interactive session's input carries. `over` sets variables of
    the hook's environment, None unsetting one."""
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_ENTRYPOINT"}  # this test may run in a session
    env.update(KILL_SESSION_LOG=log, **({"CLAUDE_CODE_ENTRYPOINT": entrypoint} if entrypoint else {}))
    for k, v in over.items():
        env.pop(k, None) if v is None else env.update({k: v})
    t0 = time.monotonic()
    r = subprocess.run(["bash", HOOK], input=json.dumps({"session_id": sid, "reason": reason, "hook_event_name":
                                                          "SessionEnd", "cwd": base, "transcript_path": "/x",
                                                          **({"scratchpad_dir": scratchpad} if scratchpad else {})}),
                       capture_output=True, text=True, env=env, timeout=60)
    return r, time.monotonic() - t0


def running(p):
    time.sleep(0.2)
    return p.poll() is None


checks = []
try:
    sid, other = str(uuid.uuid4()), str(uuid.uuid4())
    new = os.path.join(base, "s", "123456789012", "scratchpad")  # the layout scratchpads have now: no session id
    old = os.path.join(base, "-Users-x", sid, "scratchpad")  # the layout they had until December
    bins = os.path.join(base, "bin")
    os.makedirs(bins)
    for name in ("blind-run", "pool-run"):
        with open(os.path.join(bins, name), "w") as f:
            f.write(SLEEP + "\n")

    a = proc(os.path.join(new, "mysqld.sock"), sid)
    a2 = proc(new, sid, extra=("--port", "1"))  # the folder itself, no slash after it
    b = proc(os.path.join(new, "tomcat"), other)
    c = proc(os.path.join(base, "elsewhere", "server"), sid)
    d = proc(os.path.join(old, "run.log"), None, prog="perl")
    e = proc(os.path.join(new, "perl-run"), sid, prog="perl")
    e2 = proc(alias + new[len(base):] + "/tail", None, prog="perl") if alias else None
    e3 = proc(os.path.join(base, "s", "999", "scratchpad", "perl-run"), sid, prog="perl")
    n = proc(os.path.join(new, "grep-log"), other, extra=(f"CLAUDE_CODE_SESSION_ID={sid}", "x"))
    q1 = proc(os.path.join(new, "brief.md"), sid, argv0="claude", extra=("-p", "x"))
    q2 = proc(os.path.join(new, "brief.md"), sid, script=os.path.join(bins, "blind-run"))
    q3 = proc(os.path.join(new, "brief.md"), sid, script=os.path.join(bins, "pool-run"))
    q4 = proc(os.path.join(old, "brief.md"), None, argv0="claude", extra=("-p", "x"))
    o2 = proc(os.path.join(old, "server"), other)
    s1 = proc(os.path.join(new, "claude"), sid, extra=("--port", "1"))
    s2 = proc(os.path.join(new, "brief.md"), sid, argv0="/x/bin/claude", extra=("-p", "x"))
    k3 = proc(os.path.join(new, "k3"), sid + "0")
    settle([x for x in (a, a2, b, d, e, e2, e3, n, q1, q2, q3, q4, s1, s2, k3, o2) if x])  # c names none to wait for
    r, _ = hook(sid, "prompt_input_exit", "cli", new)
    checks.append(("exit 0 with nothing on stdout", r.returncode == 0 and r.stdout == ""))
    checks.append(("a process naming a scratchpad, its environment the session's: stopped", not running(a)))
    checks.append(("a process naming a scratchpad folder with no slash after it, its environment the session's: "
                   "stopped", not running(a2)))
    checks.append(("a process naming a scratchpad, its environment another session's: left running", running(b)))
    checks.append(("a process of the session's naming no scratchpad: left running", running(c)))
    checks.append(("a process whose arguments name the session's id, its environment another session's: left "
                   "running", running(n)))
    checks.append(("a process naming /<session id>/scratchpad/, the older layout, with no session in its environment: "
                   "stopped", not running(d)))
    checks.append(("a platform binary (/usr/bin/perl), whose environment ps -E does not show, naming the input's "
                   "scratchpad_dir: stopped", not running(e)))
    checks.append(("a platform binary naming the input's scratchpad_dir without /private in front: stopped",
                   e2 is not None and not running(e2)))
    checks.append(("a platform binary naming another scratchpad folder: left running", running(e3)))
    checks.append(("a `claude` process, a blind-run and a pool-run naming the session's scratchpad, their environment "
                   "the session's: left running", running(q1) and running(q2) and running(q3)))
    checks.append(("a `claude` naming the older layout's /<session id>/scratchpad/: left running", running(q4)))
    checks.append(("a `claude` run by its path (/x/bin/claude): left running", running(s2)))
    checks.append(("a process naming <scratchpad>/claude as an argument, not as its program: stopped", not running(s1)))
    checks.append(("a process naming a scratchpad, its environment the session's id and a character more: left "
                   "running", running(k3)))
    checks.append(("the log names the session, the reason and each process stopped",
                   os.path.exists(log) and f"session {sid} ended (prompt_input_exit); stopping:" in open(log).read()
                   and all(str(x.pid) in open(log).read() for x in (a, a2, d, e))
                   and str(b.pid) not in open(log).read()))
    checks.append(("a process naming the older layout's /<session id>/scratchpad/, its environment another session's: "
                   "stopped", not running(o2)))
    checks.append(("when every process it stopped ends on SIGTERM, it forces nothing", "force-killed" not in
                   open(log).read()))

    # a closed terminal ends an interactive session with reason other, a headless run ends with it too, fresh or
    # resumed, and CLAUDE_CODE_ENTRYPOINT tells them apart (Claude Code 2.1.358, 2026-12-24); a headless run's input
    # carries no scratchpad_dir, and it is left alone whatever its reason
    for reason, entrypoint, stops in (("logout", "cli", True), ("clear", "cli", True), ("other", "cli", True),
                                      ("other", "sdk-cli", False), ("other", None, False),
                                      ("other", "claude-vscode", False), ("prompt_input_exit", None, True),
                                      ("prompt_input_exit", "sdk-cli", False),
                                      ("clear", "sdk-cli", False), ("resume", "cli", False), ("", "cli", False)):
        f = proc(os.path.join(new, f"r-{reason or 'none'}-{entrypoint}"), sid)
        settle([f])
        hook(sid, reason, entrypoint, new if entrypoint == "cli" else None)
        checks.append((f"reason {reason or '(none)'!r}, entrypoint {entrypoint or '(unset)'}: the session's process "
                       + ("stopped" if stops else "left running"), running(f) != stops))

    g = proc(os.path.join(new, "stubborn"), sid, code="stubborn")
    m = proc(os.path.join(new, "becomes"), sid, code="becomes")
    settle([g, m])
    fake = os.path.join(base, "fakebin")
    os.makedirs(fake)
    pslog = os.path.join(base, "ps-calls")
    with open(os.path.join(fake, "ps"), "w") as f:
        f.write('#!/bin/sh\nprintf \'%s\\n\' "$*" >> "$PSLOG"\nexec /bin/ps "$@"\n')
    os.chmod(os.path.join(fake, "ps"), 0o755)
    r, took = hook(sid, "prompt_input_exit", "cli", new, PATH=fake + os.pathsep + os.environ["PATH"], PSLOG=pslog)
    forced = [ln for ln in open(log).read().splitlines() if "force-killed:" in ln]
    checks.append(("one that ignores SIGTERM is killed after about 5 s, and the log says so, naming it alone",
                   not running(g) and 4 < took < 20 and forced and forced[-1].endswith(f"force-killed: {g.pid}")))
    checks.append(("one that stops naming a scratchpad after SIGTERM, under the same pid, is not force-killed",
                   running(m)))
    calls = open(pslog).read().splitlines() if os.path.exists(pslog) else []
    checks.append(("the wait looks again at the processes it stopped alone, not at every process",
                   sum(c.startswith("-ax ") for c in calls) == 1 and sum(c.startswith("-p ") for c in calls) == 10))

    home = os.path.join(base, "home")
    w = proc(os.path.join(new, "w"), sid)
    settle([w])
    hook(sid, "prompt_input_exit", "cli", new, HOME=home, KILL_SESSION_LOG=None)
    dflt = os.path.join(home, ".claude", "logs", "kill-session-scratchpad-procs.log")
    checks.append(("with KILL_SESSION_LOG unset, it logs to ~/.claude/logs/kill-session-scratchpad-procs.log",
                   not running(w) and os.path.exists(dflt) and f"session {sid} ended" in open(dflt).read()))

    v = proc(os.path.join(base, "s", "777", "scratchpad", "v"), None, prog="perl")
    settle([v])
    hook(sid, "prompt_input_exit", "cli", base)
    checks.append(("an input scratchpad_dir that is not a scratchpad folder widens nothing", running(v)))

    h = proc(os.path.join(new, "h"), sid)
    k = proc(os.path.join(base, "-Users-x", "notauuid", "scratchpad", "k"), None, prog="perl")
    k2 = proc(os.path.join(new, "k2"), sid + "0")
    settle([h, k, k2])
    for bad in ("", "../x", "*", sid[:-1], sid + "0", "notauuid"):
        hook(bad, "prompt_input_exit", "cli", new)
    checks.append(("a session id that is not uuid-shaped (empty, a path, a glob, one character short or long, or a "
                   "word that is a folder above a scratchpad) stops nothing, a process carrying the long one included",
                   running(h) and running(k) and running(k2)))
finally:
    for p in started:
        if p.poll() is None:
            os.kill(p.pid, signal.SIGKILL)
            p.wait()
    shutil.rmtree(base, ignore_errors=True)

failed = [n for n, ok in checks if not ok]
for n, ok in checks:
    print(("ok   " if ok else "FAIL ") + n)
print(f"{len(checks) - len(failed)}/{len(checks)} passed")
sys.exit(1 if failed else 0)
