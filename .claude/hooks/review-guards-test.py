#!/usr/bin/env python3
"""Tests for review-guards.py. Each case feeds the hook what Claude Code sends a PreToolUse hook (JSON on stdin) and
reads its answer: a refusal, or nothing. Run `python3 review-guards-test.py [HOOK]`; HOOK defaults to the file beside
this one, so a changed copy can be tested, and with no HOOK given it also checks that the command-reading text the two
review hooks share is the same in both. Exit 0 when every case passes, 1 otherwise."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "review-guards.py")
FLAG = "OPENMRS_APPLICATION_DATA_DIRECTORY"
LAUNCH = ('{"type":"user","message":{"role":"user","content":[{"type":"text","text":"Base directory for this skill: '
          '/h/.claude/skills/pr-review\\n\\n# PR review"}]}}\n')
# The entry a session carries listing the skills invoked in it, after a compaction or a resume (shape on record)
RESUMED = ('{"type":"attachment","attachment":{"type":"invoked_skills","skills":[{"name":"verify","path":"userSettings:'
           'verify","content":"Base directory for this skill: /h/.claude/skills/verify\\n"},{"name":"pr-review","path":'
           '"userSettings:pr-review","content":"Base directory for this skill: /h/.claude/skills/pr-review\\n\\n# PR '
           'review"}]}}\n')
RESULT = ('{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"x","content":"Base directory for '
          'this skill: /h/.claude/skills/pr-review\\nmore"}]}}\n')
# A user message whose text quotes the launch line, beside a tool result that opens with it
PASTED = ('{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"x","content":"Base directory for '
          'this skill: /h/.claude/skills/pr-review\\n"},{"type":"text","text":"see: Base directory for this skill: '
          '/h/.claude/skills/pr-review\\n"}]}}\n')
# An assistant's text that opens with the launch line, and an attachment of another kind listing it
SAID = ('{"type":"assistant","message":{"content":[{"type":"text","text":"Base directory for this skill: '
        '/h/.claude/skills/pr-review\\n is the line it printed"}]}}\n')
LISTED = ('{"type":"attachment","attachment":{"type":"skill_listing","skills":[{"name":"pr-review","content":"Base '
          'directory for this skill: /h/.claude/skills/pr-review\\n"}]}}\n')
WRITTEN = ('{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Write","input":{"file_path":"/x/n.md",'
           '"content":"Base directory for this skill: /h/.claude/skills/pr-review\\n"}}]}}\n')
MENTION = ('{"type":"assistant","message":{"content":[{"type":"text","text":"a transcript holds \\"Base directory '
           'for this skill: /h/.claude/skills/pr-review\\" when it ran"}]}}\n')
QUOTED = ('{"type":"user","message":{"content":[{"type":"tool_result","content":"notes.md:3: Base directory for this '
          'skill: /h/.claude/skills/pr-review\\nmore"}]}}\n')
OTHER = ('{"type":"user","message":{"content":[{"type":"text","text":"Base directory for this skill: '
         '/h/.claude/skills/pr-review-notes\\n"}]}}\n')
VM = "-Xmx512m -Xms512m --add-opens=java.base/java.lang=ALL-UNNAMED -Djava.security.manager=allow"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    return path


def hook(command, cwd, transcript=None, env=None, raw=None, agent=None):
    """The hook's refusal reason, None when it lets the command run; raises on a crash or a malformed answer. With
    agent, the call is that subagent's: Claude Code adds its agent_id and agent_type (the coordinator's probe)."""
    e = {k: v for k, v in os.environ.items() if k not in ("MAVEN_OPTS", "MAVEN_ARGS", "MAVEN_BASEDIR",
                                                          "JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "_JAVA_OPTIONS")
         and not k.endswith("_RUNTIME_PROPERTIES_FILE")}
    e.update(env or {})
    data = raw if raw is not None else json.dumps({"session_id": "t", "transcript_path": transcript, "cwd": cwd,
                                                   "hook_event_name": "PreToolUse", "tool_name": "Bash",
                                                   "tool_input": {"command": command},
                                                   **({"agent_id": agent, "agent_type": "general-purpose"}
                                                      if agent is not None else {})})
    p = subprocess.run([sys.executable, HOOK], input=data, capture_output=True, text=True, env=e, timeout=60)
    if p.returncode != 0 or p.stderr:
        raise RuntimeError(f"exit {p.returncode}: {p.stderr.strip()}")
    if not p.stdout.strip():
        return None
    out = json.loads(p.stdout)["hookSpecificOutput"]
    if out["hookEventName"] != "PreToolUse" or out["permissionDecision"] != "deny":
        raise RuntimeError(f"unexpected answer {out}")
    return out["permissionDecisionReason"]


def rig(path, properties):
    """A standalone's folder: its jar, its run script, and openmrs-runtime.properties holding `properties` (or none)."""
    write(f"{path}/openmrs-standalone.jar", "")
    write(f"{path}/run-on-unix.sh", "#!/bin/bash\n\njava -jar openmrs-standalone.jar\n")
    write(f"{path}/run-on-mac.sh", "#!/bin/bash\n\njava -jar openmrs-standalone.jar\n")
    if properties is not None:
        write(f"{path}/openmrs-runtime.properties", properties)
    return path


def nest(k):
    """A word substituted from k commands, each inside the one before: k - 1 substitutions nested in the first."""
    return "$(echo " * k + "x" + ")" * k


def shared(name):
    """The text between the shared-text markers in a hook beside this file, or "" when the markers are missing."""
    text = open(os.path.join(HERE, name)).read()
    start, end = text.find("# ---- Reading a Bash command:"), text.find("# ---- end of the shared text ----")
    return text[start:end] if 0 <= start < end else ""


def main():
    t = tempfile.mkdtemp(prefix="review-guards-test-")
    om = os.path.dirname(write(f"{t}/om/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
    write(f"{om}/webapp/pom.xml", "<project><parent><groupId>org.openmrs</groupId></parent></project>")
    plain = os.path.dirname(write(f"{t}/plain/pom.xml", "<project><groupId>com.example</groupId></project>"))
    cfg = os.path.dirname(write(f"{t}/cfg/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
    write(f"{cfg}/.mvn/maven.config", f"-D{FLAG}=/x/\n")
    jvm = os.path.dirname(write(f"{t}/jvm/pom.xml", "<project><groupId>org.openmrs.module</groupId></project>"))
    write(f"{jvm}/.mvn/jvm.config", f"-D{FLAG}=/x/\n")
    up = os.path.dirname(write(f"{t}/up/sub/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
    write(f"{t}/up/.mvn/maven.config", "-Dmaven.repo.local=/x\n")
    nopom = f"{t}/nopom"
    os.makedirs(nopom)
    jvmrepo = os.path.dirname(write(f"{t}/jvmrepo/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
    write(f"{jvmrepo}/.mvn/jvm.config", "-Dmaven.repo.local=/x\n")
    near = os.path.dirname(write(f"{t}/near/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
    write(f"{near}/.mvn/maven.config", "-Dmaven.repo.local=/x\n")
    write(f"{near}/sub/pom.xml", "<project><groupId>org.openmrs</groupId></project>")
    write(f"{near}/sub/.mvn/maven.config", "-o\n")
    # a module's pom given with --file, its own .mvn/ naming the repository, in a folder with none (hooks round 9)
    fileapi = f"{t}/fileapi"
    write(f"{fileapi}/api/pom.xml", "<project><groupId>org.openmrs</groupId></project>")
    write(f"{fileapi}/api/.mvn/maven.config", "-Dmaven.repo.local=/x\n")
    tailcfg = os.path.dirname(write(f"{t}/tailcfg/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
    write(f"{tailcfg}/.mvn/maven.config", "-Dmaven.repo.local.tail=/x\n")
    skipcfg = os.path.dirname(write(f"{t}/skipcfg/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
    write(f"{skipcfg}/.mvn/maven.config", "-Dmaven.install.skip=true\n")
    skipjvm = os.path.dirname(write(f"{t}/skipjvm/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
    write(f"{skipjvm}/.mvn/jvm.config", "-Dmaven.install.skip=true\n")
    wrapped = {}
    for v in ("3.8.4", "3.9.9"):
        wrapped[v] = os.path.dirname(write(f"{t}/w{v}/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
        write(f"{wrapped[v]}/.mvn/wrapper/maven-wrapper.properties", "distributionUrl=https://repo.maven.apache.org/"
              f"maven2/org/apache/maven/apache-maven/{v}/apache-maven-{v}-bin.zip\n")
        write(f"{wrapped[v]}/sub/pom.xml", "<project><groupId>org.openmrs</groupId></project>")
        write(f"{wrapped[v]}/sub/.mvn/maven.config", "-o\n")  # a .mvn of its own, with no wrapper in it
    disk = write(f"{t}/scripts/disk.sh", "set -u\nmvn -o -q install -pl api\n")
    # a maven.config line opening with # is a comment: Maven 3.9.10 dropped it (MavenCli, 2026-12-22)
    hashed = {}
    for name, text in (("hashrepo", "# -Dmaven.repo.local=/x\n"), ("hashskip", "# -Dmaven.install.skip=true\n"),
                       ("hashbeside", "# the scratch repository\n-Dmaven.repo.local=/x\n")):
        hashed[name] = os.path.dirname(write(f"{t}/{name}/pom.xml",
                                             "<project><groupId>org.openmrs</groupId></project>"))
        write(f"{hashed[name]}/.mvn/maven.config", text)
    scripts = {}
    for name, text, mode in (("envbash.sh", "#!/usr/bin/env bash\nmvn install\n", 0o755),
                             ("noshebang", "mvn install\n", 0o755), ("noexec.sh", "#!/bin/bash\nmvn install\n", 0o644),
                             ("p.py", "#!/usr/bin/env python3\nmvn = install = 0\n", 0o755),
                             ("stale.sh", "mvn install\n", 0o644), ("harmless.sh", "echo hi\n", 0o644),
                             ("binary", "\x7fELF\x00\nmvn install\n", 0o755),
                             ("big.sh", "mvn install\n" + "#" * (1 << 20) + "\n", 0o755),
                             ("rigbuild.sh", "#!/bin/bash\nsource ./flags.sh\nfor t in a b; do\n  mvn $(mvnflags $t) "
                              "-pl webapp -am install -Dmaven.test.skip=true > log-$t 2>&1\ndone\n", 0o755),
                             ("args.sh", 'mvn "$@" install\n', 0o644), ("serve.sh", "mvn jetty:run\n", 0o644),
                             ("inner.sh", "bash -c 'mvn install'\n", 0o644),
                             ("dash.sh", "#!/bin/dash\nmvn install\n", 0o755),
                             ("ksh.sh", "#!/bin/ksh\nmvn install\n", 0o755)):
        scripts[name] = write(f"{t}/scripts/{name}", text)
        os.chmod(scripts[name], mode)
    with_repo = write(f"{t}/settings-repo.xml", "<settings><localRepository>/x</localRepository></settings>\n")
    without_repo = write(f"{t}/settings-plain.xml", "<settings><offline>true</offline></settings>\n")
    # Maven's own conf/settings.xml gives its localRepository inside a comment (3.9.10)
    commented_repo = write(f"{t}/settings-commented.xml", "<settings>\n  <!-- localRepository\n   | The path to the "
                           "local repository maven will use to store artifacts.\n   |\n   | Default: ${user.home}/.m2/"
                           "repository\n  <localRepository>/path/to/local/repo</localRepository>\n  -->\n</settings>\n")
    empty_repo = write(f"{t}/settings-empty.xml", "<settings><localRepository> </localRepository></settings>\n")
    bare = rig(f"{t}/bed/rig", f"tomcatport=18123\nvm_arguments={VM}\napplication_data_directory=appdata\n")
    good = rig(f"{t}/good", f"vm_arguments={VM} -D{FLAG}={t}/good/appdata/\n")
    cont = rig(f"{t}/cont", f"vm_arguments={VM} \\\n    -D{FLAG}={t}/cont/appdata/\nx=1\n")
    novm = rig(f"{t}/novm", "tomcatport=18124\n")
    spaced = rig(f"{t}/spaced", f"  vm_arguments = {VM} -D{FLAG}={t}/spaced/appdata/\n")
    write(f"{t}/versioned/openmrs-standalone-2.6.0.jar", "")
    write(f"{t}/versioned/openmrs-runtime.properties", f"vm_arguments={VM}\n")
    noprops = rig(f"{t}/noprops", None)
    # where the folder holds no openmrs-runtime.properties the standalone can open, missing, unreadable or a folder
    # alike, it reads ~/.OpenMRS/openmrs-runtime.properties, the user's own (standalone f588fc9: Bootstrap.java:101,
    # OpenmrsUtil.getRuntimeProperties; hooks round 11)
    lockedprops = rig(f"{t}/lockedprops", f"vm_arguments={VM} -D{FLAG}={t}/lockedprops/appdata/\n")
    os.chmod(f"{lockedprops}/openmrs-runtime.properties", 0)
    dirprops = rig(f"{t}/dirprops", None)
    os.makedirs(f"{dirprops}/openmrs-runtime.properties")
    nojar = f"{t}/nojar"  # a folder the command copies the standalone into
    os.makedirs(nojar)
    # user.home moves Maven's local repository to its .m2/repository (Maven 3.9.10, 2026-12-23)
    homecfg = os.path.dirname(write(f"{t}/homecfg/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
    write(f"{homecfg}/.mvn/maven.config", "-Duser.home=/x\n")
    homejvm = os.path.dirname(write(f"{t}/homejvm/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
    write(f"{homejvm}/.mvn/jvm.config", "-Duser.home=/x\n")
    lookalike = rig(f"{t}/lookalike", f"vm_arguments={VM} -D{FLAG}_OLD={t}/lookalike/appdata/\n")
    cdrig = rig(f"{t}/cdrig", f"vm_arguments={VM}\n")  # its run script changes to its own folder first
    write(f"{cdrig}/run-on-unix.sh", '#!/bin/bash\ncd "$(dirname "$0")"\njava -jar openmrs-standalone.jar\n')
    noscript = rig(f"{t}/noscript", f"vm_arguments={VM}\n")  # its run script copied in by the command that runs it
    os.remove(f"{noscript}/run-on-unix.sh")
    echorig = rig(f"{t}/echorig", f"vm_arguments={VM}\n")  # its run script starts nothing
    write(f"{echorig}/run-on-unix.sh", "#!/bin/bash\necho starting\n")
    # a blank data directory, or a bare -D where a JVM reads it, and two vm_arguments lines (hooks round 5)
    blankvm = rig(f"{t}/blankvm", f"vm_arguments={VM} -D{FLAG}=\n")
    barevm = rig(f"{t}/barevm", f"vm_arguments={VM} -D{FLAG}\n")
    twovm = rig(f"{t}/twovm", f"vm_arguments={VM} -D{FLAG}={t}/twovm/appdata/\nvm_arguments={VM}\n")
    # a key ends at =, : or a blank, as java.util.Properties.load reads it: Bootstrap reads vm_arguments through it
    # (the standalone's Bootstrap.java:101 and OpenmrsUtil.java:185; hooks round 6)
    colonvm = rig(f"{t}/colonvm", f"vm_arguments:{VM} -D{FLAG}={t}/colonvm/appdata/\n")
    keyblank = rig(f"{t}/keyblank", f"vm_arguments {VM} -D{FLAG}={t}/keyblank/appdata/\n")
    barejvm = os.path.dirname(write(f"{t}/barejvm/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
    write(f"{barejvm}/.mvn/jvm.config", f"-D{FLAG}\n")
    barecfg = os.path.dirname(write(f"{t}/barecfg/pom.xml", "<project><groupId>org.openmrs</groupId></project>"))
    write(f"{barecfg}/.mvn/maven.config", f"-D{FLAG}\n")
    capital = os.path.dirname(write(f"{t}/capital/pom.xml", "<project><name>OpenMRS Core</name></project>"))
    # hooks round 12: what the launcher reads, as the standalone's own code does (f588fc9): the runtime properties
    # named after the first WAR in tomcat/webapps (StandaloneUtil.getContextName), looked for in the JVM's current
    # folder, then at the path <NAME>_RUNTIME_PROPERTIES_FILE gives, then in the launcher's user.home/.OpenMRS
    # (OpenmrsUtil.getRuntimeProperties), and read as java.util.Properties reads them
    refapp = rig(f"{t}/refapp", None)
    write(f"{refapp}/tomcat/webapps/refapp.war", "")
    write(f"{refapp}/refapp-runtime.properties", f"vm_arguments={VM} -D{FLAG}={refapp}/appdata/\n")
    refbare = rig(f"{t}/refbare", None)
    write(f"{refbare}/tomcat/webapps/refapp.war", "")
    write(f"{refbare}/refapp-runtime.properties", f"vm_arguments={VM}\n")
    refother = rig(f"{t}/refother", f"vm_arguments={VM} -D{FLAG}={t}/refother/appdata/\n")  # not the WAR's name
    write(f"{refother}/tomcat/webapps/refapp.war", "")
    away = f"{t}/away"  # a folder holding no jar and no runtime properties
    os.makedirs(away)
    elsewhere = write(f"{t}/elsewhere/rig.properties", f"vm_arguments={VM} -D{FLAG}={t}/elsewhere/appdata/\n")
    elsebare = write(f"{t}/elsewhere/bare.properties", f"vm_arguments={VM}\n")
    home12 = f"{t}/home12"  # a user.home of a rig's own, its .OpenMRS holding properties that name the data directory
    write(f"{home12}/.OpenMRS/openmrs-runtime.properties", f"vm_arguments={VM} -D{FLAG}={home12}/appdata/\n")
    emptyhome = f"{t}/emptyhome"
    os.makedirs(emptyhome)
    exploded = rig(f"{t}/exploded", f"vm_arguments={VM} -D{FLAG}={t}/exploded/appdata/\n")  # its WAR unpacked
    os.makedirs(f"{exploded}/tomcat/webapps/refapp")
    tabvm = rig(f"{t}/tabvm", f"vm_arguments={VM}\t-D{FLAG}={t}/tabvm/appdata/\n")  # a tab between two options
    appjar = rig(f"{t}/appjar", f"vm_arguments={VM}\n")  # a rig holding another jar too
    write(f"{appjar}/app.jar", "")
    prevcont = rig(f"{t}/prevcont", f"x=1 \\\nvm_arguments={VM} -D{FLAG}={t}/prevcont/appdata/\n")
    crlines = rig(f"{t}/crlines", f"vm_arguments={VM}\r-D{FLAG}={t}/crlines/appdata/\r")
    escapedkey = rig(f"{t}/escapedkey", f"vm\\u005farguments={VM} -D{FLAG}={t}/escapedkey/appdata/\n")
    escapedvalue = rig(f"{t}/escapedvalue", f"vm_arguments={VM} -D\\u004f{FLAG[1:]}={t}/escapedvalue/appdata/\n")
    badescape = rig(f"{t}/badescape", f"vm_arguments={VM} -Dx=\\u12g4\n")
    commentcont = rig(f"{t}/commentcont", f"# a note \\\nvm_arguments={VM} -D{FLAG}={t}/commentcont/appdata/\n")
    evenslash = rig(f"{t}/evenslash", f"x=1\\\\\nvm_arguments={VM} -D{FLAG}={t}/evenslash/appdata/\n")
    hashcont = rig(f"{t}/hashcont", f"vm_arguments={VM} \\\n#-D{FLAG}={t}/hashcont/appdata/\n")
    bom = rig(f"{t}/bom", f"\ufeffvm_arguments={VM} -D{FLAG}={t}/bom/appdata/\n")
    blankafter = rig(f"{t}/blankafter", f"vm_arguments={VM} \\\n\n-D{FLAG}={t}/blankafter/appdata/\n")
    # a line that is a backslash alone goes on into an empty line, which ends it: the lines after it are read on
    bsempty = rig(f"{t}/bsempty", f"\\\n\nvm_arguments={VM} -D{FLAG}={t}/bsempty/appdata/\n")
    homevm = rig(f"{t}/homevm", f"vm_arguments={VM} -Duser.home={t}/homevm/h\n")
    # a wrapper's properties whose comment names another Maven than the one its distributionUrl pins
    for v, said in (("3.8.4", "3.9.9"), ("3.9.9", "3.8.4")):
        wrapped["said" + v] = os.path.dirname(write(f"{t}/said{v}/pom.xml",
                                                    "<project><groupId>org.openmrs</groupId></project>"))
        write(f"{wrapped['said' + v]}/.mvn/wrapper/maven-wrapper.properties", f"# tried apache-maven-{said}\n"
              f"distributionUrl=https://repo.maven.apache.org/maven2/org/apache/maven/apache-maven/{v}/apache-maven-"
              f"{v}-bin.zip\n")
    review = write(f"{t}/review.jsonl", '{"type":"user","message":{"content":"hi"}}\n' + LAUNCH)
    resumed = write(f"{t}/resumed.jsonl", RESUMED)
    short = write(f"{t}/short.jsonl", LAUNCH.replace("skills/pr-review", "skills/pr-review-short"))
    shortresumed = write(f"{t}/shortresumed.jsonl", RESUMED.replace("skills/pr-review", "skills/pr-review-short"))
    other = write(f"{t}/other.jsonl", '{"type":"user","message":{"content":"hi"}}\n' + MENTION + QUOTED + OTHER + RESULT
                  + WRITTEN + PASTED + SAID + LISTED)
    plainlog = write(f"{t}/plain.jsonl", '{"type":"user","message":{"content":"hi"}}\n')
    quotedfirst = write(f"{t}/quotedfirst.jsonl", RESULT + LAUNCH)  # a launch-like line before the launch
    big = f"{t}/big.jsonl"
    head = '{"type":"user","message":{"content":"'
    start = (1 << 20) - 20  # the header starts 20 bytes before the end of the hook's first 1 MiB read
    with open(big, "w") as f:
        f.write(head + "x" * (start - LAUNCH.index('"text":"Base') - len(head) - 4) + '"}}\n' + LAUNCH)
    with open(big, "rb") as f:
        assert f.read()[start:start + 12] == b'"text":"Base'

    D = f"-D{FLAG}"
    incident = (f"B={t}/bed; cd $B/rig && nohup python3 -I -c 'import os,sys; os.setsid(); os.execvp(sys.argv[1], "
                f"sys.argv[1:])' /Library/Java/JavaVirtualMachines/jdk-21.jdk/Contents/Home/bin/java "
                f"-Drig.marker=bed123rig -jar openmrs-standalone.jar -commandline > $B/logs/rig-base.log 2>&1 &\n"
                f"sleep 3; pgrep -f 'rig.marker=bed123rig' ; echo launched")
    R = review
    cases = [
        # (name, command, cwd, transcript, env, refused: None | the words the reason must hold)
        ("the 2026-12-12 rig start", incident, t, R, None, f"starts the standalone in {bare}"),
        ("the same start outside a review", incident, t, plainlog, None, None),
        ("the same start with the data dir in vm_arguments", incident.replace(f"B={t}/bed; cd $B/rig", f"cd {good}"),
         t, R, None, None),
        ("a data dir named on the launcher only", f"cd {bare} && java {D}={bare}/appdata/ -jar openmrs-standalone.jar",
         t, R, None, "a -D on this command does not reach it"),
        ("vm_arguments continued onto the next line", "java -jar openmrs-standalone.jar", cont, R, None, None),
        ("no vm_arguments: the launcher's default", "java -jar openmrs-standalone.jar", novm, R, None,
         f"starts the standalone in {novm}, whose openmrs-runtime.properties gives the server JVM no {FLAG} in "
         f"vm_arguments, so it would log to ~/.OpenMRS/openmrs.log"),
        ("no properties to read", "java -jar openmrs-standalone.jar", noprops, R, None,
         f"starts the standalone in {noprops}, which holds no openmrs-runtime.properties the standalone can open, so "
         f"it reads ~/.OpenMRS/openmrs-runtime.properties instead"),
        ("no properties to read, whatever the Java option variables name", "java -jar openmrs-standalone.jar", noprops,
         R, {"JAVA_TOOL_OPTIONS": f"{D}=/x/"}, "holds no openmrs-runtime.properties"),
        ("no properties to read, through the run script", "./run-on-unix.sh", noprops, R, None,
         "holds no openmrs-runtime.properties"),
        ("no properties to read, the server class started by java", f"java {D}=/x/ -cp openmrs-standalone.jar "
         f"org.openmrs.standalone.ApplicationController", noprops, R, None, "holds no openmrs-runtime.properties"),
        ("properties that cannot be read", "java -jar openmrs-standalone.jar", lockedprops, R, None,
         "holds no openmrs-runtime.properties"),
        ("a folder in the properties' place", "java -jar openmrs-standalone.jar", dirprops, R, None,
         "holds no openmrs-runtime.properties"),
        ("no properties to read, outside a review", "java -jar openmrs-standalone.jar", noprops, plainlog, None, None),
        ("no properties and no jar: a rig the command makes is let through",
         f"cp {noprops}/openmrs-standalone.jar . && java -jar openmrs-standalone.jar", nojar, R, None, None),
        ("a folder not on disk is let through", f"mkdir {t}/later && cd {t}/later && java -jar openmrs-standalone.jar",
         t, R, None, None),
        ("the jar by its absolute path", f"java -Xmx1g -jar {bare}/openmrs-standalone.jar -commandline", bare, R,
         None, f"starts the standalone in {bare}"),
        ("the run script", "./run-on-unix.sh", bare, R, None, f"starts the standalone in {bare}"),
        ("the run script through bash, after an export", f'export S={bare}; cd "$S" && bash -x run-on-unix.sh', t, R,
         None, f"starts the standalone in {bare}"),
        ("the run script read, not run", "cat run-on-unix.sh; sed -n 1p run-on-unix.sh", bare, R, None, None),
        ("another jar", "java -jar target/app.jar", bare, R, None, None),
        ("the standalone in a heredoc body", "cat > start.sh <<'EOF'\njava -jar openmrs-standalone.jar\nEOF", bare, R,
         None, None),
        ("server, no data dir", "mvn jetty:run", om, R, None, "starts an OpenMRS server"),
        ("server, no data dir, outside a review", "mvn jetty:run", om, plainlog, None, None),
        ("server, data dir named", f"mvn jetty:run {D}=/tmp/x/", om, R, None, None),
        ("server, the user's own data named", f"mvn jetty:run {D}=$HOME/.OpenMRS/", om, R, None, None),
        ("server, data dir in MAVEN_OPTS", "mvn jetty:run", om, R, {"MAVEN_OPTS": f"{D}=/x/"}, None),
        ("server, data dir in MAVEN_ARGS", "mvn jetty:run", om, R, {"MAVEN_ARGS": f"{D}=/x/"}, None),
        ("server, data dir in .mvn/maven.config", "mvn jetty:run", cfg, R, None, None),
        ("server, data dir in .mvn/jvm.config", "mvn jetty:run", jvm, R, None, None),
        ("server, a pom that does not name openmrs", "mvn jetty:run", plain, R, None, None),
        ("server, no pom", "mvn jetty:run", nopom, R, None, None),
        ("a test run", "mvn test", om, R, None, "builds or tests"),
        # a build or test run is refused unless its test JVM gets the data directory: the command line, MAVEN_ARGS,
        # maven.config and the Java option variables reach a forked test JVM, MAVEN_OPTS and jvm.config do not
        # (surefire 3.2.5, Maven 3.9.10, 2026-12-24)
        ("a test run, data dir named", f"mvn test {D}=/x/", om, R, None, None),
        ("a test run, data dir in MAVEN_ARGS", "mvn test", om, R, {"MAVEN_ARGS": f"{D}=/x/"}, None),
        ("a test run, data dir in .mvn/maven.config", "mvn test", cfg, R, None, None),
        ("a test run, data dir in MAVEN_OPTS alone", "mvn test", om, R, {"MAVEN_OPTS": f"{D}=/x/"}, "builds or tests"),
        ("a test run, data dir in .mvn/jvm.config alone", "mvn test", jvm, R, None, "builds or tests"),
        ("a test run, data dir in JAVA_TOOL_OPTIONS", "mvn test", om, R, {"JAVA_TOOL_OPTIONS": f"{D}=/x/"}, None),
        ("a test run, user.home named", "mvn test -Duser.home=/tmp/h", om, R, None, None),
        ("a test run, a blank data dir", f"mvn test {D}=", om, R, None, "builds or tests"),
        ("a compile", "mvn -o compile", om, R, None, "`compile` builds or tests"),
        ("a package that skips its tests", "mvn package -DskipTests", om, R, None, "`package` builds or tests"),
        ("surefire's goal by prefix", "mvn surefire:test -Dtest=FooTest", om, R, None, "`surefire:test`"),
        ("failsafe's goal by coordinates", "mvn org.apache.maven.plugins:maven-failsafe-plugin:3.2.5:integration-test",
         om, R, None, "maven-failsafe-plugin:3.2.5:integration-test"),
        ("a clean alone", "mvn clean", om, R, None, None),
        ("a dependency tree", "mvn dependency:tree", om, R, None, None),
        ("a test run outside a review", "mvn test", om, plainlog, None, None),
        ("a test run in a project that does not name openmrs", "mvn test", plain, R, None, None),
        # 2026-12-24's refutation, round 1: the rest of what the rule reaches, each case passing on the hook then
        *[(f"the {g} phase", f"mvn {g}", om, R, None, f"`{g}` builds or tests") for g in (
            "process-classes", "test-compile", "process-test-classes", "prepare-package", "pre-integration-test",
            "integration-test", "post-integration-test")],
        ("surefire's goal with an execution id", "mvn surefire:test@it", om, R, None, "`surefire:test@it`"),
        ("a test run after one naming the data dir", f"mvn test {D}=/x/ && mvn test", om, R, None, "builds or tests"),
        ("a test run after a clean", "mvn clean test", om, R, None, "`test` builds or tests"),
        ("a test run after a run of another project", f"mvn -f {plain} test; mvn test", om, R, None, "builds or tests"),
        ("a test run in a project naming OpenMRS in capitals", "mvn test", capital, R, None, "builds or tests"),
        ("a test run where no pom is on disk", "mvn test", nopom, R, None, None),
        ("the refusal gives the flags", "mvn test", om, R, None, f"Add -D{FLAG}=<scratch>/ -Dlog4j2.configurationFile="),
        ("the refusal says MAVEN_OPTS does not reach", "mvn test", om, R, None,
         "one in MAVEN_OPTS or .mvn/jvm.config does not"),
        ("the refusal says how to use the user's own data", "mvn test", om, R, None,
         f"name it: -D{FLAG}=$HOME/.OpenMRS/"),
        ("a compile is told the flag is asked for on every mvn", "mvn -o compile", om, R, None,
         "on every mvn, a build that runs no tests included"),
        ("a test run, data dir in _JAVA_OPTIONS", "mvn test", om, R, {"_JAVA_OPTIONS": f"{D}=/x/"}, None),
        ("failsafe's goal by prefix", "mvn failsafe:integration-test", om, R, None, "`failsafe:integration-test`"),
        ("a test run after a run that builds nothing", "mvn clean; mvn test", om, R, None, "builds or tests"),
        ("the build refusal says what a test of it would do", "mvn test", om, R, None,
         "a test of it that starts OpenMRS would log to ~/.OpenMRS/openmrs.log"),
        ("another plugin's goal of a surefire goal's name", "mvn other:verify", om, R, None, None),
        ("a test run inside a double-quoted $(...)", 'x="$(mvn test)"', om, R, None, "builds or tests"),
        ("a test run after a double-quoted $(...) holding a single-quoted quote",
         "echo \"$(grep -o '(a|b)=\"[^\"]*\"' notes.md)\"; mvn surefire:test", om, R, None, "`surefire:test`"),
        ("a backquote inside double quotes reads its \\\" as bash does", 'x="`mvn test \\"-Duser.home=/tmp/h\\"`"', om,
         R, None, None),
        ("a backquote outside double quotes keeps its \\\" as bash does", 'x=`mvn test \\"-Duser.home=/tmp/h\\"`', om,
         R, None, "builds or tests"),
        ("a PR comment quoting `mvn clean install` in a heredoc inside a double-quoted $(...) runs no mvn",
         "gh pr comment 7 --body \"$(cat <<'EOF'\nRun `mvn clean install` first.\nEOF\n)\"", om, R, None, None),
        ("a test run in a double-quoted $(...) after an unquoted one across lines",
         'x=$(\necho a\n); y="$(mvn test)"', om, R, None, "builds or tests"),
        ("a test run after such a comment is refused all the same",
         "gh pr comment 7 --body \"$(cat <<'EOF'\nRun `mvn clean install` first.\nEOF\n)\" && mvn test", om, R,
         None, "builds or tests"),
        ("failsafe:verify is refused all the same", "mvn failsafe:verify", om, R, None, "`failsafe:verify`"),
        ("a wrapper pinning 3.8.4, data dir in MAVEN_ARGS, which its Maven does not read", "./mvnw test",
         wrapped["3.8.4"], R, {"MAVEN_ARGS": f"{D}=/x/"}, "builds or tests"),
        ("an install naming the repository and the data dir", f"mvn install -Dmaven.repo.local=/s {D}=/x/", om, R,
         None, None),
        ("an install naming neither: the install refusal first", "mvn install", om, R, None, "shared ~/.m2/repository"),
        ("deploy-war by plugin coordinates, after a cd",
         "cd webapp && mvn org.eclipse.jetty:jetty-maven-plugin:9.4.35.v20201120:deploy-war", om, R, None,
         "jetty-maven-plugin:9.4.35.v20201120:deploy-war"),
        ("server, pom given with -f", "mvn -f webapp/pom.xml jetty:run-war", om, R, None, "jetty:run-war"),
        ("server, -f to a project without openmrs", f"mvn -f {plain} jetty:run", om, R, None, None),
        ("server, cd to a project without openmrs", "cd ../plain && mvn jetty:run", om, R, None, None),
        ("server, cd through an assigned variable", f"P={plain}; cd $P && mvn jetty:run", om, R, None, None),
        ("a test run, cd through ${P:?message} the command assigned",
         f"P={om}; cd \"${{P:?no such dir}}\" && mvn test", plain, R, None, "builds or tests"),
        ("a test run, cd through ${P?} the command assigned", f"P={om}; cd \"${{P?}}\" && mvn test", plain, R, None,
         "builds or tests"),
        ("a double-quoted sh -c string's $(...) is split by that shell: what it prints may name the directory",
         'bash -c "mvn $(cat f) test"', om, R, None, None),
        ("a quoted $(...) inside that string stays one word, taken as a goal", 'bash -c "mvn \\"$(cat f)\\" test"',
         om, R, None, "builds or tests"),
        ("a test run, cd through ${P:?} the command assigned", f"P={om}; cd \"${{P:?}}\" && mvn test", plain, R, None,
         "builds or tests"),
        ("jetty run-exploded", "mvn jetty:run-exploded", om, R, None, "jetty:run-exploded"),
        ("jetty start", "mvn -Pdev -P x jetty:start", om, R, None, "jetty:start"),
        ("a jetty goal that starts nothing", "mvn jetty:help", om, R, None, None),
        ("mvnw", "./mvnw jetty:run", om, R, None, "jetty:run"),
        ("an env assignment before mvn", "FOO=1 env mvn -pl webapp jetty:run", om, R, None, "jetty:run"),
        ("after another command", "ls; nohup mvn jetty:run > log 2>&1 &", om, R, None, "jetty:run"),
        ("in a subshell", "(cd webapp && mvn jetty:run)", om, R, None, "jetty:run"),
        ("in a heredoc body", "cat > run.sh <<'EOF'\nmvn jetty:run\nEOF\nchmod +x run.sh", om, R, None, None),
        ("in an indented heredoc body", "cat <<-END > run.sh\n\tmvn jetty:run\n\tEND", om, R, None, None),
        ("after a heredoc", "cat > n.txt <<EOF\nnote\nEOF\nmvn jetty:run", om, R, None, "jetty:run"),
        ("in a quoted argument", 'echo "mvn jetty:run"', om, R, None, None),
        ("a command that cannot be split", 'mvn jetty:run "', om, R, None, None),
        ("a review's install", "mvn clean install -DskipTests", om, R, None, "pr-review session"),
        ("a review's install in a then branch", "if [ -d api ]; then mvn -q install -DskipTests; fi", om, R, None,
         "pr-review session"),
        ("a standalone started in a loop body", f"for i in 1; do java -jar {bare}/openmrs-standalone.jar; done", bare,
         R, None, f"starts the standalone in {bare}"),
        ("a review's install, repo named", "mvn install -Dmaven.repo.local=/tmp/r", om, R, None, "builds or tests"),
        ("a review's install, repo in MAVEN_ARGS", "mvn install", om, R, {"MAVEN_ARGS": "-Dmaven.repo.local=/x"},
         "builds or tests"),
        ("a review's install, repo in MAVEN_OPTS", "mvn install", om, R, {"MAVEN_OPTS": "-Dmaven.repo.local=/x"},
         "builds or tests"),
        # user.home moves the repository wherever Maven 3.9.10 read it, and a blank one stopped Maven (2026-12-23)
        ("a review's install, user.home named", "mvn install -Duser.home=/s", om, R, None, None),
        ("a review's install, user.home in MAVEN_OPTS", "mvn install", om, R, {"MAVEN_OPTS": "-Duser.home=/s"}, "builds or tests"),
        ("a review's install, user.home in MAVEN_ARGS", "mvn install", om, R, {"MAVEN_ARGS": "-Duser.home=/s"}, None),
        ("a review's install, user.home in JDK_JAVA_OPTIONS", "mvn install", om, R,
         {"JDK_JAVA_OPTIONS": "-Duser.home=/s"}, None),
        ("a review's install, user.home in .mvn/maven.config", "mvn install", homecfg, R, None, None),
        ("a review's install, user.home in .mvn/jvm.config", "mvn install", homejvm, R, None, "builds or tests"),
        ("a review's install, a blank user.home", "mvn install -Duser.home=", om, R, None, None),
        ("a review's install, a bare user.home in MAVEN_OPTS", "mvn install", om, R, {"MAVEN_OPTS": "-Duser.home"},
         "builds or tests"),
        ("a property that only starts with user.home's", "mvn install -Duser.homedir=/s", om, R, None,
         "pr-review session"),
        ("user.home given to another program", "java -Duser.home=/s -version; mvn install", om, R, None,
         "pr-review session"),
        ("a review's install, repo in a parent's .mvn/maven.config", "mvn install", up, R, None, "builds or tests"),
        ("a review's deploy", "mvn deploy", plain, R, None, "deploy"),
        ("a review's install-file, no pom", "mvn install:install-file -Dfile=x.jar", nopom, R, None,
         "install:install-file"),
        ("a review's verify", "mvn verify", om, R, None, "builds or tests"),
        ("an install outside a review", "mvn clean install", om, plainlog, None, None),
        ("a session resumed from a review", "mvn install", om, resumed, None, "pr-review session"),
        ("a pr-review-short session's install", "mvn install", om, short, None, "pr-review session"),
        ("a session resumed from pr-review-short", "mvn install", om, shortresumed, None, "pr-review session"),
        ("a session that only mentions the header", "mvn install", om, other, None, None),
        ("a launch past the first read", "mvn install", om, big, None, "pr-review session"),
        ("no transcript", "mvn install", om, f"{t}/missing.jsonl", None, None),
        ("both rules: the server is named first", "mvn install jetty:run", om, R, None, "starts an OpenMRS server"),
        # wrappers and their options (hooks round 1)
        ("an install behind /usr/bin/env and an assignment", "/usr/bin/env JAVA_HOME=/x mvn -o clean install", om, R,
         None, "pr-review session"),
        ("a server behind env -u and an assignment", "env -u CI JAVA_HOME=/x mvn jetty:run", om, R, None, "jetty:run"),
        ("an install behind env -i", "env -i PATH=/usr/bin mvn install", om, R, None, "pr-review session"),
        ("an install inside env -S", "env -S 'mvn install'", om, R, None, "pr-review session"),
        ("a server in the folder env -C names", f"env -C {om} mvn jetty:run", t, R, None, "jetty:run"),
        ("env -C into a project without openmrs", f"env -C {plain} mvn jetty:run", om, R, None, None),
        ("an install behind timeout and its duration", "timeout -s KILL 600 mvn install", om, R, None,
         "pr-review session"),
        ("an install behind caffeinate -t and its value", "caffeinate -t 5 mvn install", om, R, None,
         "pr-review session"),
        ("an install behind setsid", "setsid mvn install", om, R, None, "pr-review session"),
        ("an install behind exec -a and its value", "exec -a m mvn install", om, R, None, "pr-review session"),
        ("an install behind command", "command mvn install", om, R, None, "pr-review session"),
        ("an install behind time -o and its value", "time -o t.txt mvn install", om, R, None, "pr-review session"),
        ("an install behind stdbuf -o and its value", "stdbuf -o L mvn install", om, R, None, "pr-review session"),
        ("an install behind arch -arch and its value", "arch -arch arm64 mvn install", om, R, None,
         "pr-review session"),
        ("an install behind gtimeout", "gtimeout 60 mvn install", om, R, None, "pr-review session"),
        ("an install behind nohup", "nohup mvn install", om, R, None, "pr-review session"),
        ("an install behind nice -n", "nice -n 10 mvn install", om, R, None, "pr-review session"),
        ("an install behind sudo -u", "sudo -u someone mvn install", om, R, None, "pr-review session"),
        ("command -v runs nothing", "command -v mvn install", om, R, None, None),
        ("command -V runs nothing either", "command -V mvn install", om, R, None, None),
        # the standalone's server class started directly
        ("the server class started by java", f"cd {bare} && java -Xmx1g -cp openmrs-standalone.jar:lib/x.jar "
         f"{'org.openmrs.standalone.ApplicationController'} -commandline", t, R, None, "server class"),
        ("the server class with the property among its JVM options", f"cd {bare} && java {D}={bare}/appdata/ -cp "
         f"openmrs-standalone.jar org.openmrs.standalone.ApplicationController", t, R, None, None),
        ("the server class with the property after the class name", f"cd {bare} && java -cp openmrs-standalone.jar "
         f"org.openmrs.standalone.ApplicationController {D}=/x/", t, R, None, "server class"),
        ("the server class with the property in JAVA_TOOL_OPTIONS", f"JAVA_TOOL_OPTIONS={D}=/x/ java -cp "
         f"{bare}/openmrs-standalone.jar org.openmrs.standalone.ApplicationController", bare, R, None, None),
        ("the launcher with the property in JAVA_TOOL_OPTIONS", f'JAVA_TOOL_OPTIONS="{D}=/x/" java -jar '
         f"openmrs-standalone.jar", bare, R, None, None),
        ("the launcher with the property exported earlier", f"export JDK_JAVA_OPTIONS={D}=/x/; cd {bare} && java -jar "
         f"openmrs-standalone.jar", t, R, None, None),
        ("the launcher with the property assigned but not exported", f"JAVA_TOOL_OPTIONS={D}=/x/; java -jar "
         f"openmrs-standalone.jar", bare, R, None, f"starts the standalone in {bare}"),
        ("the launcher with the property in the inherited _JAVA_OPTIONS", "java -jar openmrs-standalone.jar", bare, R,
         {"_JAVA_OPTIONS": f"{D}=/x/"}, None),
        # continued lines
        ("an install continued over lines", "mvn -q \\\n  -DskipTests \\\n  install", om, R, None,
         "pr-review session"),
        ("a server whose property is on a continued line", f"mvn jetty:run \\\n  {D}=/x/", om, R, None, None),
        # each Maven run's own arguments
        ("the repo named only by another command", "echo maven.repo.local; mvn install", om, R, None,
         "pr-review session"),
        ("the repo named by the first run only", "mvn install -Dmaven.repo.local=/x && mvn install", om, R, None,
         "pr-review session"),
        ("the repo with -D and a space", "mvn -D maven.repo.local=/x install", om, R, None, "builds or tests"),
        ("the repo in MAVEN_ARGS before the command", "MAVEN_ARGS=-Dmaven.repo.local=/x mvn install", om, R, None,
         "builds or tests"),
        ("the repo in MAVEN_OPTS exported earlier", "export MAVEN_OPTS=-Dmaven.repo.local=/x; mvn install", om, R,
         None, "builds or tests"),
        ("the repo in MAVEN_OPTS assigned, not exported", "MAVEN_OPTS=-Dmaven.repo.local=/x; mvn install", om, R,
         None, "pr-review session"),
        ("the repo in MAVEN_OPTS assigned, exported before the session",
         "MAVEN_OPTS=-Dmaven.repo.local=/x; mvn install", om, R, {"MAVEN_OPTS": ""}, "builds or tests"),
        ("the repo in JAVA_TOOL_OPTIONS", "JAVA_TOOL_OPTIONS=-Dmaven.repo.local=/x mvn install", om, R, None, "builds or tests"),
        ("the repo in .mvn/jvm.config", "mvn install", jvmrepo, R, None, "builds or tests"),
        ("the nearest .mvn names no repo, a parent's does", "mvn install", f"{near}/sub", R, None,
         "pr-review session"),
        ("-f to a project whose nearest .mvn names no repo", "mvn -f sub/pom.xml install", near, R, None,
         "pr-review session"),
        ("the project's own .mvn names the repo", "mvn install", near, R, None, "builds or tests"),
        ("a settings file with a localRepository", f"mvn -s {with_repo} install", om, R, None, "builds or tests"),
        ("a settings file without one", f"mvn --settings={without_repo} install", om, R, None, "pr-review session"),
        ("a settings file with one, given with --settings=", f"mvn --settings={with_repo} install", om, R, None, "builds or tests"),
        ("a value that names the repo's property is no define", "mvn -Dnote=maven.repo.local install", om, R, None,
         "pr-review session"),
        ("the data directory as an environment variable", f"{FLAG}=/x/ mvn jetty:run", om, R, None, "jetty:run"),
        ("the data directory with -D and a space", f"mvn jetty:run -D {FLAG}=/x/", om, R, None, None),
        # programs that start nothing
        ("pgrep naming the jar", "pgrep -fl -- -jar openmrs-standalone.jar", bare, R, None, None),
        ("echo naming java and the jar", "echo java -jar openmrs-standalone.jar", bare, R, None, None),
        ("the jar given to a program that is not java", "native-image -jar openmrs-standalone.jar", bare, R, None,
         None),
        ("bash -n on the run script", "bash -n run-on-unix.sh", bare, R, None, None),
        ("the run script sourced", ". ./run-on-unix.sh", bare, R, None, f"starts the standalone in {bare}"),
        ("the run script sourced by name", "source run-on-unix.sh", bare, R, None, f"starts the standalone in {bare}"),
        ("the mac run script", "./run-on-mac.sh", bare, R, None, f"starts the standalone in {bare}"),
        ("the jar after a non-standalone jar", "java -jar app.jar openmrs-standalone.jar", bare, R, None, None),
        ("another jar run with the standalone's as its argument, both on disk: no standalone starts",
         "java -jar app.jar openmrs-standalone.jar", appjar, R, None, None),
        # heredocs, comments, redirections
        ("a heredoc ended by a quoted word with a hyphen",
         "cat > run.sh <<'RUN-IT'\nmvn install\nRUN-IT\nchmod +x run.sh", om, R, None, None),
        ("a heredoc ended by a backslashed word", "cat > run.sh <<\\EOF\nmvn install\nEOF", om, R, None, None),
        ("the second of two heredocs on one line", "cat <<A > a.txt; cat <<B > b.txt\nx\nA\nmvn install\nB", om, R,
         None, None),
        ("an install after two heredocs on one line", "cat <<A > a.txt; cat <<B > b.txt\nx\nA\ny\nB\nmvn install",
         om, R, None, "pr-review session"),
        ("the jar under ~", "java -jar ~/bed/rig/openmrs-standalone.jar", bare, R, {"HOME": t},
         f"starts the standalone in {bare}"),
        ("a here-string is not a heredoc", 'cat <<<"x"\nmvn install', om, R, None, "pr-review session"),
        ("a heredoc fed to bash", "bash <<'EOF'\nmvn install\nEOF", om, R, None, "pr-review session"),
        ("a heredoc fed to bash that changes directory", f"bash -s <<EOF\ncd {plain}\nmvn jetty:run\nEOF", om, R,
         None, None),
        ("a heredoc fed to python", "python3 <<'EOF'\nmvn install\nEOF", om, R, None, None),
        ("bash -c", "bash -c 'mvn install'", om, R, None, "pr-review session"),
        ("sh -c", "sh -c 'mvn install'", om, R, None, "pr-review session"),
        ("zsh on the run script", "zsh run-on-unix.sh", bare, R, None, f"starts the standalone in {bare}"),
        ("a run script that changes to its own folder through a printed path, run by bash from outside it: not read",
         "bash cdrig/run-on-unix.sh", t, R, None, None),
        ("a run script the same command copies in, run by bash: taken as the one the standalone ships",
         f"cp {bare}/run-on-unix.sh . && bash run-on-unix.sh", noscript, R, None,
         f"starts the standalone in {noscript}"),
        ("a run script the hook reads that starts nothing, run by bash: judged by what it runs",
         "bash run-on-unix.sh", echorig, R, None, None),
        ("bash -c that changes directory", f'bash -c "cd {plain} && mvn jetty:run"', om, R, None, None),
        ("bash -o and its value before -c", "bash -o pipefail -c 'mvn install'", om, R, None, "pr-review session"),
        ("bash -c and -- before the string", "bash -c -- 'mvn install'", om, R, None, "pr-review session"),
        ("an install after then", "if [ -d x ]; then mvn install; fi", om, R, None, "pr-review session"),
        ("an install after else", "if [ -d x ]; then :; else mvn install; fi", om, R, None, "pr-review session"),
        ("an install after elif", "if [ -d x ]; then :; elif mvn -q install; then :; fi", om, R, None,
         "pr-review session"),
        ("an install in a while condition", "while mvn -q install; do break; done", om, R, None, "pr-review session"),
        ("an install in an until condition", "until mvn -q install; do sleep 9; done", om, R, None,
         "pr-review session"),
        ("an install after !", "! mvn -q install", om, R, None, "pr-review session"),
        ("an install in a group", "{ mvn -q install; }", om, R, None, "pr-review session"),
        ("an install in a loop", "for m in a b; do mvn -pl $m install; done", om, R, None, "pr-review session"),
        ("an install in a case", "case x in x) mvn install;; esac", om, R, None, "pr-review session"),
        ("an install after an if", "if [ -d x ]; then echo x; fi; mvn install", om, R, None, "pr-review session"),
        ("a redirection to a file named install", "mvn test > install", om, R, None, "builds or tests"),
        ("a redirection of both streams", "mvn -q &> log install", om, R, None, "pr-review session"),
        ("an install after a comment's semicolon", "ls # ; mvn install", om, R, None, None),
        ("an install after a comment with an apostrophe", "ls # don't\nmvn install", om, R, None, "pr-review session"),
        ("a # inside a word", "echo a#b; mvn install", om, R, None, "pr-review session"),
        ("an install in backquotes", "x=`mvn install`", om, R, None, "pr-review session"),
        ("an install after a heredoc", "cat > notes.txt <<'EOF'\nhello\nEOF\nmvn install", om, R, None,
         "pr-review session"),
        ("an install after a heredoc whose tabs <<- strips", "cat <<-EOF > x.txt\n\thello\n\tEOF\nmvn install", om,
         R, None, "pr-review session"),
        ("an empty word is not a separator", 'mvn -P "" install', om, R, None, "pr-review session"),
        ("a heredoc fed to bash -n", "bash -n <<'EOF'\nmvn install\nEOF", om, R, None, None),
        ("a loop over words naming the jar", "for w in java -jar openmrs-standalone.jar; do echo $w; done", bare, R,
         None, None),
        ("an install behind env - and an assignment", "env - PATH=/usr/bin mvn install", om, R, None,
         "pr-review session"),
        ("a server in the folder env --chdir= names", f"env --chdir={om} mvn jetty:run", t, R, None, "jetty:run"),
        ("the server class as another jar's argument",
         "java -jar tool.jar org.openmrs.standalone.ApplicationController", bare, R, None, None),
        ("the server class from a jar in another folder", f"java -cp {bare}/openmrs-standalone.jar "
         f"org.openmrs.standalone.ApplicationController", t, R, None,
         f"starts the standalone in {t}, which holds no openmrs-runtime.properties"),
        ("the repo with --define=", "mvn --define=maven.repo.local=/x install", om, R, None, "builds or tests"),
        ("the repo with --define and a space", "mvn --define maven.repo.local=/x install", om, R, None, "builds or tests"),
        ("the .mvn MAVEN_BASEDIR names", f"MAVEN_BASEDIR={near} mvn install", f"{near}/sub", R, None, "builds or tests"),
        ("a global settings file with a localRepository", f"mvn -gs {with_repo} install", om, R, None, "builds or tests"),
        # goals
        ("jetty:start", "mvn jetty:start", om, R, None, "jetty:start"),
        ("jetty:run-war", "mvn jetty:run-war", om, R, None, "jetty:run-war"),
        ("jetty:run-exploded", "mvn org.eclipse.jetty:jetty-maven-plugin:run-exploded", om, R, None, "run-exploded"),
        ("a profile named install", "mvn -P install package", om, R, None, "builds or tests"),
        ("a module named install", "mvn -pl install package", om, R, None, "builds or tests"),
        ("the pom with --file=", f"mvn --file={om}/pom.xml jetty:run", t, R, None, "jetty:run"),
        ("the pom's folder with -f", f"mvn -f {om} jetty:run", t, R, None, "jetty:run"),
        ("a versioned standalone jar", "java -jar openmrs-standalone-2.6.0.jar", f"{t}/versioned", R, None,
         "starts the standalone in"),
        ("vm_arguments with spaces around =", "java -jar openmrs-standalone.jar", spaced, R, None, None),
        ("deploy-file", "mvn deploy:deploy-file -Dfile=x.jar", nopom, R, None, "deploy:deploy-file"),
        ("an install with an execution id", "mvn install:install@default-install", om, R, None,
         "install:install@default-install"),
        ("a server goal with an execution id", "mvn jetty:run@x", om, R, None, "jetty:run@x"),
        # directories
        ("a subshell's cd ends with it", f"(cd {plain}; ls); mvn jetty:run", om, R, None, "jetty:run"),
        ("popd returns", f"pushd {plain} && popd && mvn jetty:run", om, R, None, "jetty:run"),
        ("popd sets the folder cd - returns to", f"pushd {om} && popd && cd - && mvn jetty:run", plain, R, None,
         "jetty:run"),
        ("cd -- then a folder", f"cd -- {om} && mvn jetty:run", plain, R, None, "jetty:run"),
        ("cd - returns", f"cd {plain} && cd - && mvn jetty:run", om, R, None, "jetty:run"),
        ("$PWD", f"cd {bare} && java -jar $PWD/openmrs-standalone.jar", t, R, None, f"starts the standalone in {bare}"),
        # a property whose name only starts with the one wanted names nothing, wherever it is given
        ("another property whose name starts with the repo's", "mvn install -Dmaven.repo.local.ignored=1", om, R, None,
         "pr-review session"),
        ("the repo's tail alone in .mvn/maven.config", "mvn install", tailcfg, R, None, "pr-review session"),
        ("vm_arguments naming a property that only starts with the data directory's",
         f"cd {lookalike} && java -jar openmrs-standalone.jar", t, R, None, f"starts the standalone in {lookalike}"),
        ("the repo's tail alone in MAVEN_OPTS", "mvn install", om, R, {"MAVEN_OPTS": "-Dmaven.repo.local.tail=/x"},
         "pr-review session"),
        # bash arrays the command assigns
        ("the repo named in an array the command assigns",
         'S=/s; R=(-Dmaven.repo.local=$S/m2 -Dmaven.repo.local.tail=); mvn install "${R[@]}"', om, R, None, "builds or tests"),
        ("an array that names no repo", 'R=(-DskipTests); mvn install "${R[@]}"', om, R, None, "pr-review session"),
        ("an install among an array's goals", 'G=(clean install); mvn "${G[@]}"', om, R, None,
         "`install` in a pr-review session"),
        ("an array assigned over lines", 'R=(\n  -DskipTests\n  -Dmaven.repo.local=/x\n)\nmvn install "${R[*]}"', om, R,
         None, "builds or tests"),
        ("an array's words run nothing", "R=(mvn install); echo ${#R[@]}", om, R, None, None),
        ("an install after an empty array", "ARGS=(); mvn install", om, R, None, "pr-review session"),
        ("an install after an array closed on a line of its own", 'R=(\n  -DskipTests\n)\nmvn install "${R[@]}"', om, R,
         None, "pr-review session"),
        ("a standalone started from an array", f'B={bare}; J=(java -jar $B/openmrs-standalone.jar); "${{J[@]}}"', bare,
         R, None, f"starts the standalone in {bare}"),
        ("an array assigned in a subshell ends with it", '(R=(-Dmaven.repo.local=/x)); mvn install "${R[@]}"', om, R,
         None, "pr-review session"),
        # an unquoted $NAME or ${NAME} the command assigned is split into words, as bash splits it
        ("the repo among the words of an unquoted variable", 'M="-o -B -Dmaven.repo.local=/s/m2"; mvn $M install', om,
         R, None, "builds or tests"),
        ("the repo among the words of an unquoted ${NAME}", 'M="-o -Dmaven.repo.local=/s/m2"; mvn ${M} install', om,
         R, None, "builds or tests"),
        ("the repo on the second line of an unquoted variable", 'M="-o\n-Dmaven.repo.local=/s/m2"; mvn $M install',
         om, R, None, "builds or tests"),
        ("a program and its option held in a variable", "MVN='mvn -o'; $MVN install", om, R, None,
         "pr-review session"),
        ("goals held in an unquoted variable", 'G="clean install"; mvn $G', om, R, None, "`install` in a pr-review"),
        ("goals held in a quoted variable stay one word", 'G="clean install"; mvn "$G"', om, R, None, None),
        ("an unquoted empty variable is no word", "E=; $E mvn install", om, R, None, "pr-review session"),
        ("a variable assigned for the one command only is not split", 'M=-Dmaven.repo.local=/x mvn $M install', om,
         R, None, "pr-review session"),
        ("an unquoted variable the command did not assign is still read", "mvn -f $PWD jetty:run", om, R, None,
         "starts an OpenMRS server"),
        ("goals held in an unquoted variable inside an array", 'G="clean install"; A=($G); mvn "${A[@]}"', om, R,
         None, "`install` in a pr-review"),
        ("options in a variable before a continued line", 'M="-o -Dmaven.repo.local=/x"; mvn $M\\\n  install', om,
         R, None, "builds or tests"),
        ("a variable at the end of a longer word is read whole", f"P={om}/pom.xml; mvn --file=$P jetty:run", t, R,
         None, "starts an OpenMRS server"),
        # maven.install.skip, as Maven 3.9.10 read it (2026-12-22)
        ("an install the run skips", "mvn -B -o -q -pl api -am install -DskipTests -Dmaven.install.skip=true", om, R,
         None, "builds or tests"),
        ("an install skipped with a bare -D", "mvn install -Dmaven.install.skip", om, R, None, "builds or tests"),
        ("an install skipped with TRUE", "mvn install -Dmaven.install.skip=TRUE", om, R, None, "builds or tests"),
        ("an install the run sets to yes, which is not true", "mvn install -Dmaven.install.skip=yes", om, R, None,
         "pr-review session"),
        ("an install skipped, then not", "mvn install -Dmaven.install.skip=true -Dmaven.install.skip=false", om, R,
         None, "pr-review session"),
        ("an install skipped in MAVEN_OPTS", "mvn install", om, R, {"MAVEN_OPTS": "-Dmaven.install.skip=true"}, "builds or tests"),
        ("a bare skip in MAVEN_OPTS skips nothing", "mvn install", om, R, {"MAVEN_OPTS": "-Dmaven.install.skip"},
         "pr-review session"),
        ("a bare skip in MAVEN_ARGS", "mvn install", om, R, {"MAVEN_ARGS": "-Dmaven.install.skip"}, "builds or tests"),
        ("the skip in .mvn/maven.config", "mvn install", skipcfg, R, None, "builds or tests"),
        ("the skip in .mvn/jvm.config", "mvn install", skipjvm, R, None, "builds or tests"),
        ("a deploy whose install is skipped", "mvn deploy -Dmaven.install.skip=true", om, R, None, "builds or tests"),
        ("an install-file the skip does not reach", "mvn install:install-file -Dfile=x.jar -Dmaven.install.skip=true",
         nopom, R, None, "`install:install-file` in a pr-review"),
        ("a deploy-file the install skip does not reach", "mvn deploy:deploy-file -Dfile=x.jar -Dmaven.install.skip",
         nopom, R, None, "`deploy:deploy-file` in a pr-review"),
        # cargo's goals that start a container, which openmrs-core's webapp runs embedded in Maven's JVM
        ("openmrs-core README's cargo:run, through ../mvnw", "../mvnw cargo:run", f"{om}/webapp", R, None,
         "`cargo:run` starts an OpenMRS server"),
        ("cargo's start by the plugin's full name", "mvn org.codehaus.cargo:cargo-maven3-plugin:1.10.29:start", om, R,
         None, "starts an OpenMRS server"),
        ("cargo's restart", "mvn cargo:restart", om, R, None, "`cargo:restart` starts an OpenMRS server"),
        ("a cargo run naming the data directory", f"mvn -Dcargo.servlet.port=8081 cargo:run {D}=/x/", om, R, None,
         None),
        ("cargo goals that start no container", "mvn cargo:stop cargo:configure", om, R, None, None),
        # the script a shell runs: from the heredoc that wrote it earlier in the command, else from disk
        ("an install in a script a heredoc writes, run by bash", f"S={t}/gen; cat > $S/v1.sh <<'EOF'\nset -u\ncd {om}\n"
         "mvn -o -q install -pl api\nEOF\nbash $S/v1.sh > $S/out.txt 2>&1", t, R, None, "pr-review session"),
        ("a script a heredoc writes, naming the repo", f"cat > {t}/gen/v2.sh <<'EOF'\ncd {om}\nmvn install "
         f"-Dmaven.repo.local=/x\nEOF\nbash {t}/gen/v2.sh", t, R, None, "builds or tests"),
        ("an install in a script the command writes and runs by its path", f"cat > {t}/gen/v3.sh <<'SH'\n#!/bin/bash\n"
         f"cd {om}\nmvn install\nSH\nchmod +x {t}/gen/v3.sh && {t}/gen/v3.sh", t, R, None, "pr-review session"),
        ("a script tee writes from a heredoc", f"tee {t}/gen/v5.sh > /dev/null <<'EOF'\ncd {om}\nmvn install\nEOF\n"
         f"bash {t}/gen/v5.sh", t, R, None, "pr-review session"),
        ("an install in a script on disk, run by sh", f"sh {disk}", om, R, None, "pr-review session"),
        ("an executable script on disk whose #! runs env bash", scripts["envbash.sh"], om, R, None,
         "pr-review session"),
        ("an executable script on disk with no #!, which the shell runs", scripts["noshebang"], om, R, None,
         "pr-review session"),
        ("a script on disk that is not executable, run by its path", scripts["noexec.sh"], om, R, None, None),
        ("a python script run by its path is not read as shell", scripts["p.py"], om, R, None, None),
        ("a script the command rewrites without a heredoc is not read from disk",
         f"echo 'mvn -v' > {scripts['stale.sh']}; bash {scripts['stale.sh']}", om, R, None, None),
        ("a heredoc appended to a script is not the script", f"cat >> {t}/gen/v4.sh <<'EOF'\nmvn install\nEOF\n"
         f"bash {t}/gen/v4.sh", om, R, None, None),
        ("bash -n reads no script", f"bash -n {disk}", om, R, None, None),
        ("cat given a file writes the file, not its heredoc, to the script", f"cat {scripts['harmless.sh']} > "
         f"{t}/gen/v6.sh <<'EOF'\nmvn install\nEOF\nbash {t}/gen/v6.sh", om, R, None, None),
        ("a script written in a subshell is still there after it", f"(cat > {t}/gen/v7.sh <<'EOF'\ncd {om}\n"
         f"mvn install\nEOF\n); bash {t}/gen/v7.sh", t, R, None, "pr-review session"),
        ("a python script a heredoc writes, run by its path, is not read as shell", f"cat > {t}/gen/v8.py <<'EOF'\n"
         f"#!/usr/bin/env python3\nmvn = install = 0\nEOF\nchmod +x {t}/gen/v8.py && {t}/gen/v8.py", om, R, None,
         None),
        ("a binary run by its path is not read", scripts["binary"], om, R, None, None),
        ("a script over 1 MiB is not read", scripts["big.sh"], om, R, None, None),
        # MAVEN_ARGS, which bin/mvn reads from Maven 3.9 on, for an mvnw by the version its wrapper pins
        ("MAVEN_ARGS naming the repo before a wrapper pinning Maven 3.8", "./mvnw install", wrapped["3.8.4"], R,
         {"MAVEN_ARGS": "-Dmaven.repo.local=/x"}, "pr-review session"),
        ("MAVEN_ARGS naming user.home before a wrapper pinning Maven 3.8", "./mvnw install", wrapped["3.8.4"], R,
         {"MAVEN_ARGS": "-Duser.home=/x"}, "pr-review session"),
        ("MAVEN_ARGS naming the repo before a wrapper pinning Maven 3.9", "./mvnw install", wrapped["3.9.9"], R,
         {"MAVEN_ARGS": "-Dmaven.repo.local=/x"}, "builds or tests"),
        ("MAVEN_ARGS naming the repo before a wrapper with no properties", "./mvnw install", om, R,
         {"MAVEN_ARGS": "-Dmaven.repo.local=/x"}, "pr-review session"),
        ("MAVEN_ARGS naming the data directory before a 3.8 wrapper's jetty:run", "./mvnw jetty:run", wrapped["3.8.4"],
         R, {"MAVEN_ARGS": f"{D}=/x/"}, "starts an OpenMRS server"),
        ("a bare skip in MAVEN_ARGS before a 3.8 wrapper", "./mvnw install", wrapped["3.8.4"], R,
         {"MAVEN_ARGS": "-Dmaven.install.skip"}, "pr-review session"),
        ("a wrapper run from a subproject reads the properties beside itself", "../mvnw install",
         f"{wrapped['3.9.9']}/sub", R, {"MAVEN_ARGS": "-Dmaven.repo.local=/x"}, "builds or tests"),
        # its goals and its -f too: bin/mvn puts MAVEN_ARGS before the run's own arguments, and Maven 3.9.10 ran a goal
        # given there and built the pom its -f gave over a later -f's (2026-12-23, hooks round 7)
        ("an install given in MAVEN_ARGS before the command", "MAVEN_ARGS=install mvn", om, R, None,
         "pr-review session"),
        ("a jetty:run given in MAVEN_ARGS", "mvn", om, R, {"MAVEN_ARGS": "jetty:run"}, "starts an OpenMRS server"),
        ("an install given in MAVEN_ARGS before a wrapper pinning Maven 3.8", "./mvnw", wrapped["3.8.4"], R,
         {"MAVEN_ARGS": "install"}, None),
        ("MAVEN_ARGS's -f comes first, so its pom is the one built", f"mvn -f {om}/pom.xml jetty:run", om, R,
         {"MAVEN_ARGS": f"-f {plain}/pom.xml"}, None),
        # and its -s and -gs: Maven takes the first settings file of each kind the merged words give (hooks round 8)
        ("a settings file given in MAVEN_ARGS before the command", f"MAVEN_ARGS='-s {with_repo}' mvn install", om, R,
         None, "builds or tests"),
        ("MAVEN_ARGS's -s comes first, so its settings file is the one read",
         f"MAVEN_ARGS='-s {without_repo}' mvn -s {with_repo} install", om, R, None, "pr-review session"),
        ("a global settings file given in MAVEN_ARGS", f"MAVEN_ARGS='-gs {with_repo}' mvn install", om, R, None, "builds or tests"),
        # a command substituted inside a command, which bash runs first and which does not end it
        ("an unquoted $(...) inside a command does not end it", "mvn install -T $(nproc) -Dmaven.repo.local=/x", om, R,
         None, "builds or tests"),
        ("a backquoted command inside a command does not end it", "mvn install -T `nproc` -Dmaven.repo.local=/x", om,
         R, None, "builds or tests"),
        ("an arithmetic expansion inside a command does not end it", "mvn install -T $((2 * 2)) -Dmaven.repo.local=/x",
         om, R, None, "builds or tests"),
        ("a $(...) nested in a $(...) inside a command", "mvn install -T $(echo $(nproc)) -Dmaven.repo.local=/x", om,
         R, None, "builds or tests"),
        ("a $(...) holding quoted parentheses", "mvn install -T $(echo '(' \"(\") -Dmaven.repo.local=/x", om, R, None,
         "builds or tests"),
        ("a $(...) inside double quotes inside a $(...)", 'mvn install -T $(echo "$(echo ")")") -Dmaven.repo.local=/x',
         om, R, None, "builds or tests"),
        ("a $(...) holding a here-string", "mvn install -T $(cat <<< 4) -Dmaven.repo.local=/x", om, R, None, "builds or tests"),
        ("a heredoc opened inside a one-line $(...) is read as a heredoc",
         "X=$(cat <<EOF)\nmvn install\nEOF\nmvn -Dmaven.repo.local=/x install", om, R, None, "builds or tests"),
        ("an install in a backquote nested in a backquote is read", "V=`echo \\`mvn -q install\\``", om, R, None,
         "pr-review session"),
        ("a variable the command exported reaches a $(...)'s commands",
         "export MAVEN_OPTS=-Dmaven.repo.local=/x; V=$(mvn -q install)", om, R, None, "builds or tests"),
        ("a $(...) runs in the directory the command is in", f"cd {om} && V=$(mvn jetty:run)", t, R, None,
         "starts an OpenMRS server"),
        ("a $(...) holding a backquoted command", "mvn install -T $(echo `nproc`) -Dmaven.repo.local=/x", om, R, None,
         "builds or tests"),
        ("an install inside a $(...) is read", f"V=$(cd {om} && mvn -q install); echo $V", t, R, None,
         "pr-review session"),
        ("an install inside backquotes is read", "V=`mvn -q install`", om, R, None, "pr-review session"),
        ("an install inside a $(...) that is a command's word", "echo built: $(mvn -q install)", om, R, None,
         "pr-review session"),
        ("an install after a $(...) holding a heredoc", "B=$(cat <<'EOF'\n(see the PR)\nEOF\n)\nmvn install", om, R,
         None, "pr-review session"),
        ("an install in backquotes over two lines is read", "V=`echo built\nmvn -q install`", om, R, None,
         "pr-review session"),
        # a command substitution is a subshell: it has the shell's variables and arrays, and gives none back
        ("a variable the command assigned is expanded inside a $(...)",
         "R=-Dmaven.repo.local=/x; V=$(mvn -q $R install)", om, R, None, "builds or tests"),
        ("a variable the command exported is expanded inside a $(...)",
         "export R=-Dmaven.repo.local=/x; V=$(mvn -q $R install)", om, R, None, "builds or tests"),
        ("an array the command assigned is expanded inside a $(...)",
         'R=(-Dmaven.repo.local=/x); V=$(mvn -q "${R[@]}" install)', om, R, None, "builds or tests"),
        ("an assignment inside a $(...) does not reach the command after it",
         "V=$(R=-Dmaven.repo.local=/x); mvn -q $R install", om, R, None, "pr-review session"),
        ("a cd inside a $(...) does not move the command after it", f"V=$(cd {om}); mvn jetty:run", t, R, None, None),
        ("options assigned by local inside a $(...), in a function",
         'f() { V=$(local M="-Dmaven.repo.local=/x"; mvn $M install); }; f', om, R, None, "builds or tests"),
        ("a local inside a $(...) outside a function assigns nothing",
         'V=$(local M="-Dmaven.repo.local=/x"; mvn $M install)', om, R, None, "pr-review session"),
        ("MAVEN_OPTS the shell already has reaches a $(...)'s commands", "V=$(mvn -q install)", om, R,
         {"MAVEN_OPTS": "-Dmaven.repo.local=/x"}, "builds or tests"),
        # assignments made by a builtin, and appended with +=
        ("options assigned by declare", 'declare M="-o -Dmaven.repo.local=/x"; mvn $M install', om, R, None, "builds or tests"),
        ("options assigned by local, in a function", 'f() { local M="-Dmaven.repo.local=/x"; mvn $M install; }; f', om,
         R, None, "builds or tests"),
        ("options assigned by local, in a function defined with the keyword",
         'function f { local M="-Dmaven.repo.local=/x"; mvn $M install; }; f', om, R, None, "builds or tests"),
        ("a local outside a function assigns nothing", 'local M="-Dmaven.repo.local=/x"; mvn $M install', om, R, None,
         "pr-review session"),
        ("options assigned by readonly", 'readonly M="-Dmaven.repo.local=/x"; mvn $M install', om, R, None, "builds or tests"),
        ("options assigned by typeset", 'typeset M="-Dmaven.repo.local=/x"; mvn $M install', om, R, None, "builds or tests"),
        ("a variable declare -x exports", "declare -x MAVEN_OPTS=-Dmaven.repo.local=/x; mvn install", om, R, None,
         "builds or tests"),
        ("a variable declare assigns but does not export", "declare MAVEN_OPTS=-Dmaven.repo.local=/x; mvn install", om,
         R, None, "pr-review session"),
        ("export -n takes the export away",
         "export MAVEN_OPTS=-Dmaven.repo.local=/x; export -n MAVEN_OPTS; mvn install", om, R, None,
         "pr-review session"),
        ("options appended with +=", 'M=-o; M+=" -Dmaven.repo.local=/x"; mvn $M install', om, R, None, "builds or tests"),
        ("a value += keeps what it held", 'M=-Dmaven.repo.local=/x; M+=" -o"; mvn $M install', om, R, None, "builds or tests"),
        ("an array appended to with +=", 'R=(-o); R+=(-Dmaven.repo.local=/x); mvn "${R[@]}" install', om, R, None,
         "builds or tests"),
        ("an array += keeps what it held", 'R=(-Dmaven.repo.local=/x); R+=(-o); mvn "${R[@]}" install', om, R, None,
         "builds or tests"),
        # a word Maven takes as a goal that is wholly what a substituted command prints, options naming the repository
        # or the data directory perhaps, which neither rule sees: the run is let through (hooks round 3)
        ("an install whose options a sourced function prints", "source ./flags.sh; mvn $(mvnflags a) -pl webapp -am "
         "install -Dmaven.test.skip=true", om, R, None, None),
        ("the same install in a script run by its path", scripts["rigbuild.sh"], om, R, None, None),
        ("the same install in a script run by bash", f"bash {scripts['rigbuild.sh']}", om, R, None, None),
        ("a server whose options a substitution prints", "mvn $(flags) jetty:run", om, R, None, None),
        ("an install whose -T value is a substitution is still refused", "mvn install -T $(nproc)", om, R, None,
         "pr-review session"),
        ("an install with -T and its substituted value first is still refused", "mvn -T $(nproc) install", om, R,
         None, "pr-review session"),
        ("an install-file whose plugin version a substitution prints is refused, the substitution shown as written",
         "mvn org.apache.maven.plugins:maven-install-plugin:$(cat v):install-file -Dfile=x.jar", nopom, R, None,
         "`org.apache.maven.plugins:maven-install-plugin:$(cat v):install-file` in a pr-review"),
        ("a substitution in double quotes in a goal's place is taken as a goal", 'mvn "$(flags)" install', om, R, None,
         "pr-review session"),
        ("a variable the command does not assign, in a goal's place, is taken as a goal", "mvn $FLAGS install", om, R,
         None, "pr-review session"),
        ("MAVEN_ARGS a substitution gives is read as what it prints", "MAVEN_ARGS=$(mvnflags) mvn test", om, R, None,
         None),
        ("MAVEN_ARGS a double-quoted substitution gives, the same: bin/mvn splits the value either way",
         'MAVEN_ARGS="$(mvnflags)" mvn test', om, R, None, None),
        ("a script's own arguments are not read: its \"$@\" is taken as a goal",
         f"bash {scripts['args.sh']} -Dmaven.repo.local=/s", om, R, None, "pr-review session"),
        # an assignment after a keyword assigns, as one at the start of a command does (hooks round 3)
        ("a program assigned after then and else", "if [ -x ./mvnw ]; then MVN=./mvnw; else MVN=mvn; fi; $MVN install",
         om, R, None, "pr-review session"),
        ("options assigned after then", "if [ -d /s ]; then M=-Dmaven.repo.local=/s; fi; mvn $M install", om, R, None,
         "builds or tests"),
        ("an assignment env is given with no command assigns nothing", "env M=-Dmaven.repo.local=/s; mvn $M install",
         om, R, None, "pr-review session"),
        # a shell's option group takes a value for each o or O in it, as bash's does
        ("bash -euo and its value before -c", "bash -euo pipefail -c 'mvn install'", om, R, None, "pr-review session"),
        ("bash -euo and its value before a script", f"bash -euo pipefail {disk}", om, R, None, "pr-review session"),
        ("bash -eO and its value before -c", "bash -eO extglob -c 'mvn install'", om, R, None, "pr-review session"),
        # a redirection ends the word before it, as in bash, unless that word is a descriptor's number
        ("an install with its output redirected, no blank before >", "mvn install>log", om, R, None,
         "pr-review session"),
        ("an install with both streams redirected, no blank before &>", "mvn install&>log", om, R, None,
         "pr-review session"),
        ("an install with a here-string, no blank before <<<", "mvn install<<<y", om, R, None, "pr-review session"),
        ("the standalone with its output redirected, no blank before >", "java -jar openmrs-standalone.jar>log", bare,
         R, None, f"starts the standalone in {bare}"),
        ("a descriptor's number before > stays with it", "bash 2>/dev/null run-on-unix.sh", bare, R, None,
         f"starts the standalone in {bare}"),
        ("both streams redirected before the script a shell runs", "bash &>log run-on-unix.sh", bare, R, None,
         f"starts the standalone in {bare}"),
        # a settings file names a repository only in a localRepository that is not commented out and not blank, as
        # Maven 3.9.10 read it (2026-12-22)
        ("a settings file whose localRepository is in a comment", f"mvn -s {commented_repo} install", om, R, None,
         "pr-review session"),
        ("a settings file whose localRepository is blank", f"mvn -s {empty_repo} install", om, R, None,
         "pr-review session"),
        ("a global settings file with one, given with --global-settings", f"mvn --global-settings {with_repo} install",
         om, R, None, "builds or tests"),
        ("a global settings file with one, given with --global-settings=", f"mvn --global-settings={with_repo} install",
         om, R, None, "builds or tests"),
        # the pom Maven builds: the first -f, --file or --file= given, or one joined to -f, as Maven 3.9.10 took it
        ("a pom joined to -f", f"mvn -f{om}/pom.xml jetty:run", t, R, None, "starts an OpenMRS server"),
        ("the first of two -f", f"mvn -f {om} -f {plain} jetty:run", t, R, None, "starts an OpenMRS server"),
        ("-fae is not a -f", "mvn -fae jetty:run", om, R, None, "starts an OpenMRS server"),
        # every other form Maven 3.9.10 read an option in, through commons-cli's GnuParser (CLIManager.parse): -name is
        # --name, -name=X and --name=X give the option X, -nX gives a one-letter option n X or, where n takes no value,
        # makes X a goal; an option taking a value is never given the option after it, and each word after -- is a
        # goal (2026-12-22)
        ("a pom given with -file", f"mvn -file {om}/pom.xml jetty:run", t, R, None, "starts an OpenMRS server"),
        ("a pom given with -f=", f"mvn -f={om}/pom.xml jetty:run", t, R, None, "starts an OpenMRS server"),
        ("a pom given with --f", f"mvn --f {om}/pom.xml jetty:run", t, R, None, "starts an OpenMRS server"),
        ("-fail-at-end is not a -f", "mvn -fail-at-end jetty:run", om, R, None, "starts an OpenMRS server"),
        ("a settings file with one, given with -settings", f"mvn -settings {with_repo} install", om, R, None, "builds or tests"),
        ("a settings file with one, given with -s=", f"mvn -s={with_repo} install", om, R, None, "builds or tests"),
        ("a settings file with one, joined to -s", f"mvn -s{with_repo} install", om, R, None, "builds or tests"),
        ("the first of two settings files is the one read", f"mvn -s {without_repo} -s {with_repo} install", om, R,
         None, "pr-review session"),
        ("a repository defined with -define", "mvn -define maven.repo.local=/s install", om, R, None, "builds or tests"),
        ("a substitution as -projects' value is no goal", "mvn -projects $(echo webapp) install", om, R, None,
         "pr-review session"),
        ("a goal joined to an option that takes no value", "mvn -Uinstall", om, R, None, "`install` in a pr-review"),
        ("an option's optional value is never the option after it", "mvn --color -Dmaven.repo.local=/s install", om,
         R, None, "builds or tests"),
        ("a -D after -- is a goal", "mvn -- -Dmaven.repo.local=/s install", om, R, None, "pr-review session"),
        ("a -D and its value after -- are goals", "mvn -- -D maven.repo.local=/s install", om, R, None,
         "pr-review session"),
        ("a word after -- is a goal as written", "mvn -- -Uinstall", om, R, None, None),
        ("an option Maven 3.9.10 does not know takes no value", "mvn --non-interactive install", om, R, None,
         "pr-review session"),
        # the standalone's launcher class started by java, and Jetty 12's plugin by its coordinates
        ("the launcher class started by java", f"cd {bare} && java -cp openmrs-standalone.jar "
         "org.openmrs.standalone.Bootstrap -commandline", t, R, None, f"starts the standalone in {bare}"),
        ("the launcher class, its vm_arguments naming the data directory", f"java -cp {good}/openmrs-standalone.jar "
         "org.openmrs.standalone.Bootstrap", good, R, None, None),
        ("Jetty 12's ee10 plugin by its coordinates", "mvn org.eclipse.jetty.ee10:jetty-ee10-maven-plugin:12.0.16:run",
         om, R, None, "jetty-ee10-maven-plugin:12.0.16:run"),
        # the goals that write to the local repository: the install and deploy phases, Maven's install and deploy
        # plugins' own goals, and the OpenMRS SDK's build; another plugin's goal of such a name is none (hooks round 3)
        ("a plugin's goal named deploy that is not maven-deploy-plugin's", "mvn openmrs-sdk:deploy", om, R, None,
         None),
        ("a plugin's goal named install that is not maven-install-plugin's", "mvn cargo:install", om, R, None, None),
        ("the OpenMRS SDK's build, which runs clean install", "mvn openmrs-sdk:build", om, R, None,
         "`openmrs-sdk:build` in a pr-review"),
        ("the OpenMRS SDK's build by its coordinates",
         "mvn org.openmrs.maven.plugins:openmrs-sdk-maven-plugin:6.8.0:build", om, R, None, "6.8.0:build` in a"),
        ("the SDK's build naming the repository", "mvn openmrs-sdk:build -Dmaven.repo.local=/s", om, R, None, None),
        ("deploy-file by the deploy plugin's coordinates",
         "mvn org.apache.maven.plugins:maven-deploy-plugin:3.1.2:deploy-file -Dfile=x.jar", nopom, R, None,
         "maven-deploy-plugin:3.1.2:deploy-file` in a"),
        ("install by the install plugin's name", "mvn maven-install-plugin:install", om, R, None,
         "`maven-install-plugin:install` in a"),
        # an unquoted $NAME a redirection ends with no blank is split too, and >| writes as > does, ending no command
        # (hooks round 4)
        ("a variable's goals before a redirection with no blank", 'M="clean install"; mvn $M>log', om, R, None,
         "pr-review session"),
        ("a variable's options before a redirection with no blank", 'M="-o -Dmaven.repo.local=/s"; mvn install $M>log',
         om, R, None, "builds or tests"),
        ("a variable's goals before an input redirection with no blank", 'M="clean install"; mvn $M<in', om, R, None,
         "pr-review session"),
        (">| is no pipe: the goal after its target is read", "mvn >|log install", om, R, None, "pr-review session"),
        (">| is no pipe: the option after its target is read", "mvn install >|log -Dmaven.repo.local=/s", om, R, None,
         "builds or tests"),
        ("a script cat >| writes from a heredoc is read as written", f"cat >| {t}/gen/clob.sh <<'EOF'\nmvn install\n"
         f"EOF\nbash {t}/gen/clob.sh", om, R, None, "pr-review session"),
        # a maven.config line opening with # is a comment, as Maven 3.9.10 read it (2026-12-22)
        ("a repository named in a maven.config comment is none", "mvn install", hashed["hashrepo"], R, None,
         "pr-review session"),
        ("maven.install.skip in a maven.config comment is none", "mvn install", hashed["hashskip"], R, None,
         "pr-review session"),
        ("a maven.config comment beside a line naming the repository", "mvn install", hashed["hashbeside"], R, None,
         "builds or tests"),
        # bash -s reads its standard input, its operands its arguments; mvnDebug runs Maven; the Tomcat plugins' run
        # goals start Tomcat in Maven's JVM, as openmrs-core 2.8.x's webapp pom configures tomcat7-maven-plugin
        ("bash -s reads the heredoc fed to it, its operand an argument", "bash -s x <<'EOF'\nmvn install\nEOF", om, R,
         None, "pr-review session"),
        ("bash -s does not run its operand as a script", f"bash -s {disk} <<'EOF'\necho hi\nEOF", om, R, None, None),
        ("bash -s -c runs its string", "bash -s -c 'mvn install'", om, R, None, "pr-review session"),
        ("bash -n -s runs nothing it is fed", "bash -n -s <<'EOF'\nmvn install\nEOF", om, R, None, None),
        ("bash -s's operand is no run script", "bash -s run-on-unix.sh <<'EOF'\necho hi\nEOF", bare, R, None, None),
        ("bash -s's operand is no run script, its input piped", "echo 'echo hi' | bash -s run-on-unix.sh", bare,
         R, None, None),
        # a text a shell runs is read once for each directory and set of variables it runs with (hooks round 4)
        ("a script run again with other variables is read again",
         f"MAVEN_OPTS=-Dmaven.repo.local=/s bash {disk}; bash {disk}", om, R, None, "pr-review session"),
        ("a script run again from another directory is read again",
         f"cd {plain} && bash {scripts['serve.sh']}; cd {om} && bash {scripts['serve.sh']}", t, R, None,
         "starts an OpenMRS server"),
        ("a script read too deep to see its install is read again where it can be",
         f"bash -c 'bash -c \"bash {scripts['inner.sh']}\"'; bash {scripts['inner.sh']}", om, R, None,
         "pr-review session"),
        ("mvnDebug runs Maven", "mvnDebug install", om, R, None, "`install` in a pr-review"),
        ("tomcat7:run starts Tomcat in Maven's JVM", "mvn tomcat7:run", om, R, None, "`tomcat7:run` starts an OpenMRS"),
        ("tomcat6:run starts Tomcat in Maven's JVM", "mvn tomcat6:run", om, R, None, "`tomcat6:run` starts an OpenMRS"),
        ("the Codehaus plugin's tomcat:run", "mvn tomcat:run", om, R, None, "`tomcat:run` starts an OpenMRS"),
        ("tomcat7:run-war-only", "mvn tomcat7:run-war-only", om, R, None, "`tomcat7:run-war-only` starts an OpenMRS"),
        ("tomcat7's run-war by its coordinates", "mvn org.apache.tomcat.maven:tomcat7-maven-plugin:2.2:run-war", om, R,
         None, "tomcat7-maven-plugin:2.2:run-war` starts an OpenMRS"),
        ("tomcat7:run naming the data directory", f"mvn tomcat7:run {D}=/x/", om, R, None, None),
        ("tomcat7's deploy, to a Tomcat of its own, is no server start", "mvn tomcat7:deploy", om, R, None, None),
        # rules the docstring states that no check covered (hooks round 4)
        ("a script tee -a appends to is not read", f"tee -a {t}/gen/app.sh <<'EOF'\nmvn install\nEOF\n"
         f"bash {t}/gen/app.sh", om, R, None, None),
        ("bash -oo takes two values", f"bash -oo pipefail errexit {disk}", om, R, None, "pr-review session"),
        ("sudo -D runs the command in its directory", f"sudo -D {om} mvn jetty:run", nopom, R, None,
         "starts an OpenMRS server"),
        ("a substitution holding 20 nested is a word: as a goal it lets the run through", "mvn install " + nest(21),
         om, R, None, None),
        ("a substitution holding 21 nested ends the command holding it", "mvn install " + nest(22), om, R, None,
         "pr-review session"),
        ("an install three substitutions deep is read", "echo $(echo $(echo $(mvn install)))", om, R, None,
         "pr-review session"),
        ("an install four substitutions deep is not read", "echo $(echo $(echo $(echo $(mvn install))))", om, R, None,
         None),
        ("an install three shells deep is read", "bash <<'A'\nbash <<'B'\nbash <<'C'\nmvn install\nC\nB\nA", om, R,
         None, "pr-review session"),
        ("an install four shells deep is not read", "bash <<'A'\nbash <<'B'\nbash <<'C'\nbash <<'D'\nmvn install\nD"
         "\nC\nB\nA", om, R, None, None),
        ("a settings file that is missing names no repository", "mvn -s missing.xml install", om, R, None,
         "pr-review session"),
        ("a settings file the command writes names no repository", f"cat > {t}/gen/s.xml <<'EOF'\n<settings>"
         f"<localRepository>/x</localRepository></settings>\nEOF\nmvn -s {t}/gen/s.xml install", om, R, None,
         "pr-review session"),
        # a blank data directory names none: core takes a blank property as unset, as if none were given
        # (OpenmrsUtil.getApplicationDataDirectoryAsFile, isNotBlank); a bare -D is blank where a JVM reads it and
        # "true", a directory, where Maven does; of two on one list the last counts (hooks round 5)
        ("a blank data directory on Maven's command line names none", f"mvn jetty:run {D}=", om, R, None,
         "starts an OpenMRS server"),
        ("a data directory of blanks names none", f"mvn jetty:run '{D}= '", om, R, None, "starts an OpenMRS server"),
        ("a bare -D on Maven's command line names a directory, true", f"mvn jetty:run {D}", om, R, None, None),
        ("of two data directories on a command line the last counts: blank", f"mvn jetty:run {D}=/x/ {D}=", om, R,
         None, "starts an OpenMRS server"),
        ("of two data directories on a command line the last counts: named", f"mvn jetty:run {D}= {D}=/x/", om, R,
         None, None),
        ("a blank data directory in MAVEN_OPTS names none", "mvn jetty:run", om, R, {"MAVEN_OPTS": f"{D}="},
         "starts an OpenMRS server"),
        ("a bare -D in MAVEN_OPTS is blank to Maven's JVM", "mvn jetty:run", om, R, {"MAVEN_OPTS": D},
         "starts an OpenMRS server"),
        ("a bare -D in MAVEN_ARGS names a directory, true", "mvn jetty:run", om, R, {"MAVEN_ARGS": D}, None),
        ("a bare -D in .mvn/jvm.config is blank to Maven's JVM", "mvn jetty:run", barejvm, R, None,
         "starts an OpenMRS server"),
        ("a bare -D in .mvn/maven.config names a directory, true", "mvn jetty:run", barecfg, R, None, None),
        ("a blank data directory in vm_arguments names none", "java -jar openmrs-standalone.jar", blankvm, R, None,
         f"starts the standalone in {blankvm}"),
        ("a bare -D in vm_arguments is blank to the server JVM", "java -jar openmrs-standalone.jar", barevm, R, None,
         f"starts the standalone in {barevm}"),
        ("the server class with a blank data directory among its JVM options", f"cd {bare} && java {D}= -cp "
         f"openmrs-standalone.jar org.openmrs.standalone.ApplicationController", t, R, None, "server class"),
        ("the launcher with a blank data directory in JAVA_TOOL_OPTIONS", f'JAVA_TOOL_OPTIONS="{D}=" java -jar '
         f"{bare}/openmrs-standalone.jar", bare, R, None, f"starts the standalone in {bare}"),
        ("the server class with a bare -D among its JVM options", f"cd {bare} && java {D} -cp openmrs-standalone.jar "
         f"org.openmrs.standalone.ApplicationController", t, R, None, "server class"),
        ("a blank maven.repo.local names a repository: Maven 3.9.10 took it as the current directory",
         "mvn install -Dmaven.repo.local=", om, R, None, "builds or tests"),
        # a lone - ends a shell's options as -- does: `bash -` reads its standard input and `bash - FILE` runs FILE,
        # as bash 5.3, bash 3.2, sh and zsh 5.9 did (hooks round 5)
        ("bash - reads the heredoc fed to it", "bash - <<'EOF'\nmvn install\nEOF", om, R, None, "pr-review session"),
        ("bash - runs the script after it", f"bash - {disk}", om, R, None, "pr-review session"),
        ("sh -x - reads the heredoc fed to it", "sh -x - <<'EOF'\nmvn install\nEOF", om, R, None,
         "pr-review session"),
        # rules the docstring states that no check covered (hooks round 5)
        ("of two vm_arguments lines the last counts", "java -jar openmrs-standalone.jar", twovm, R, None,
         f"starts the standalone in {twovm}"),
        ("$OLDPWD is the directory the last cd left", f"cd {plain} && mvn -f $OLDPWD jetty:run", om, R, None,
         "starts an OpenMRS server"),
        ("sed only reads: a java -jar among its words starts nothing", "sed -n 1p java -jar openmrs-standalone.jar",
         bare, R, None, None),
        ("gh only reads: a java -jar among its words starts nothing",
         "gh pr comment 7 -b run java -jar openmrs-standalone.jar", bare, R, None, None),
        ("a pom naming OpenMRS in capitals names openmrs", "mvn jetty:run", capital, R, None,
         "starts an OpenMRS server"),
        # dash and ksh read -c, a file, standard input, - and -- as bash does on this Mac, and bash's --rcfile and
        # --init-file take the next argument as their value; a long option with none takes none (hooks round 6)
        ("dash -c runs its string", "dash -c 'mvn install'", om, R, None, "pr-review session"),
        ("ksh -c runs its string", "ksh -c 'mvn install'", om, R, None, "pr-review session"),
        ("dash runs the script after it", f"dash {disk}", om, R, None, "pr-review session"),
        ("ksh - reads the heredoc fed to it", "ksh - <<'EOF'\nmvn install\nEOF", om, R, None, "pr-review session"),
        ("an executable script on disk whose #! runs dash", scripts["dash.sh"], om, R, None, "pr-review session"),
        ("an executable script on disk whose #! runs ksh", scripts["ksh.sh"], om, R, None, "pr-review session"),
        ("bash --rcfile F -c runs its string", "bash --rcfile /dev/null -c 'mvn install'", om, R, None,
         "pr-review session"),
        ("bash --rcfile F runs the script after it", f"bash --rcfile /dev/null {disk}", om, R, None,
         "pr-review session"),
        ("bash --init-file F -c runs its string", "bash --init-file /dev/null -c 'mvn install'", om, R, None,
         "pr-review session"),
        ("sh --init-file F runs the script after it", f"sh --init-file /dev/null {disk}", om, R, None,
         "pr-review session"),
        ("a long option with no value takes none: bash --norc runs the script after it", f"bash --norc {disk}", om,
         R, None, "pr-review session"),
        # rules no check covered: a mutant survived each, the refuter's for the first three and mine for the last
        # (hooks round 6)
        ("bash +x runs the script after it", f"bash +x {disk}", om, R, None, "pr-review session"),
        ("vm_arguments followed by a colon", "java -jar openmrs-standalone.jar", colonvm, R, None, None),
        ("vm_arguments followed by a blank", "java -jar openmrs-standalone.jar", keyblank, R, None, None),
        ("a heredoc's word opening with _ opens one: its lines are no commands", "cat <<_E\nmvn install\n_E", om, R,
         None, None),
        # a relative -s is read from the run's own folder, the one a cd left, not the hook's; and --file, as -f, gives
        # the folder whose .mvn/ Maven reads, as bin/mvn finds it: a mutant survived each, the refuter's (hooks round 9)
        ("a relative -s is read from the folder a cd left", "cd ../om && mvn -s ../settings-repo.xml install", plain,
         R, None, "builds or tests"),
        ("--file gives the folder whose .mvn/ Maven reads", "mvn --file api/pom.xml install", fileapi, R, None, "builds or tests"),
        # the session test
        ("a session whose only launch text is a tool result's or a file written", "mvn install", om, other, None,
         None),
        # hooks round 12: what the launcher reads, as the standalone's own code does (f588fc9), and the folder it
        # reads it in, its JVM's current one, which is where the server JVM it starts loads its jar from by name
        ("a WAR not named openmrs, its own runtime properties naming the data directory",
         "java -jar openmrs-standalone.jar", refapp, R, None, None),
        ("a WAR not named openmrs, its own runtime properties naming none", "java -jar openmrs-standalone.jar", refbare,
         R, None, f"in {refbare}, whose refapp-runtime.properties gives the server JVM no {FLAG}"),
        ("a WAR not named openmrs, only openmrs-runtime.properties beside it: the user's own is read",
         "java -jar openmrs-standalone.jar", refother, R, None, "which holds no refapp-runtime.properties the "
         "standalone can open, so it reads ~/.OpenMRS/refapp-runtime.properties instead, the user's own"),
        ("the server class from another folder, which holds no properties: the user's own is read",
         f"java {D}=/x/ -cp {good}/openmrs-standalone.jar org.openmrs.standalone.ApplicationController", away, R, None,
         f"starts the standalone in {away}, which holds no openmrs-runtime.properties"),
        ("the server class with a refapp rig's jar, where only openmrs-runtime.properties is: the user's own is read",
         f"java {D}=/x/ -cp {refapp}/openmrs-standalone.jar org.openmrs.standalone.ApplicationController", good, R,
         None, f"starts the standalone in {good}, which holds no refapp-runtime.properties"),
        ("a refapp rig's jar by its path, from a rig holding only openmrs-runtime.properties: the user's own is read",
         f"java -jar {refapp}/openmrs-standalone.jar", good, R, None,
         f"starts the standalone in {good}, which holds no refapp-runtime.properties"),
        ("a WAR unpacked as a folder, with no .war file: the properties are named after the folder",
         "java -jar openmrs-standalone.jar", exploded, R, None,
         f"starts the standalone in {exploded}, which holds no refapp-runtime.properties"),
        ("REFAPP_RUNTIME_PROPERTIES_FILE naming a file that names the data directory, for a refapp WAR",
         "java -jar openmrs-standalone.jar", refother, R, {"REFAPP_RUNTIME_PROPERTIES_FILE": elsewhere}, None),
        ("the jar by its absolute path, from a folder holding none: its server JVM finds no jar there",
         f"java -jar {bare}/openmrs-standalone.jar", away, R, None, None),
        ("the jar by its absolute path, from another rig: that rig's properties are read",
         f"java -jar {bare}/openmrs-standalone.jar", good, R, None, None),
        ("the jar by its absolute path, from a rig whose properties name no data directory",
         f"java -jar {good}/openmrs-standalone.jar", bare, R, None, f"starts the standalone in {bare}"),
        ("OPENMRS_RUNTIME_PROPERTIES_FILE naming a file that names the data directory",
         "java -jar openmrs-standalone.jar", noprops, R, {"OPENMRS_RUNTIME_PROPERTIES_FILE": elsewhere}, None),
        ("OPENMRS_RUNTIME_PROPERTIES_FILE naming a file that names none: the refusal names that file",
         "java -jar openmrs-standalone.jar", noprops, R, {"OPENMRS_RUNTIME_PROPERTIES_FILE": elsebare},
         f"whose runtime properties file, {elsebare.replace(os.path.expanduser('~') + '/', '~/', 1)}, gives the server "
         f"JVM no {FLAG}"),  # a temporary folder under the home is shown as ~/ (hooks round 13)
        ("OPENMRS_RUNTIME_PROPERTIES_FILE naming a missing file: the user's own is read",
         "java -jar openmrs-standalone.jar", noprops, R, {"OPENMRS_RUNTIME_PROPERTIES_FILE": f"{t}/missing"},
         "so it reads ~/.OpenMRS/openmrs-runtime.properties instead"),
        ("OPENMRS_RUNTIME_PROPERTIES_FILE naming the user's own file, before a user.home of the rig's",
         "java -jar openmrs-standalone.jar", noprops, R,
         {"OPENMRS_RUNTIME_PROPERTIES_FILE": os.path.expanduser("~/.OpenMRS/openmrs-runtime.properties"),
          "JAVA_TOOL_OPTIONS": f"-Duser.home={home12}"}, "so it reads ~/.OpenMRS/openmrs-runtime.properties instead"),
        ("the launcher given a user.home of the rig's: its server JVM gets the user's, and reads the user's file",
         f"java -Duser.home={home12} -jar openmrs-standalone.jar", noprops, R, None,
         "so it reads ~/.OpenMRS/openmrs-runtime.properties instead"),
        ("a user.home of the rig's in JAVA_TOOL_OPTIONS, holding properties that name the data directory",
         "java -jar openmrs-standalone.jar", noprops, R, {"JAVA_TOOL_OPTIONS": f"-Duser.home={home12}"}, None),
        ("a user.home of the rig's in JAVA_TOOL_OPTIONS, holding none: the launcher reads none and starts nothing",
         "java -jar openmrs-standalone.jar", noprops, R, {"JAVA_TOOL_OPTIONS": f"-Duser.home={emptyhome}"}, None),
        ("the launcher given a user.home holding no properties, in a folder holding none: it starts nothing",
         f"java -Duser.home={emptyhome} -jar openmrs-standalone.jar", noprops, R, None, None),
        ("the launcher given two user.homes: the last counts, as Java takes it",
         f"java -Duser.home={home12} -Duser.home={emptyhome} -jar openmrs-standalone.jar", noprops, R, None, None),
        ("the server class given a user.home of the rig's, from a folder holding no properties: that home's is read",
         f"java -Duser.home={home12} -cp {good}/openmrs-standalone.jar org.openmrs.standalone.ApplicationController",
         away, R, None, None),
        # the runtime properties as java.util.Properties reads them
        ("vm_arguments on a line the one before continues", "java -jar openmrs-standalone.jar", prevcont, R, None,
         f"starts the standalone in {prevcont}"),
        ("lines ended by a carriage return alone", "java -jar openmrs-standalone.jar", crlines, R, None,
         f"starts the standalone in {crlines}"),
        ("vm_arguments with an escape in its key", "java -jar openmrs-standalone.jar", escapedkey, R, None, None),
        ("the data directory with an escape in its name", "java -jar openmrs-standalone.jar", escapedvalue, R, None,
         None),
        ("vm_arguments with a tab between two options: split there, as the launcher splits them",
         "java -jar openmrs-standalone.jar", tabvm, R, None, None),
        ("a malformed escape: the launcher loads no properties and starts nothing", "java -jar openmrs-standalone.jar",
         badescape, R, None, None),
        ("a comment ending in a backslash continues nothing", "java -jar openmrs-standalone.jar", commentcont, R, None,
         None),
        ("a line ending in two backslashes continues nothing", "java -jar openmrs-standalone.jar", evenslash, R, None,
         None),
        ("a # on a continued line is part of the value", "java -jar openmrs-standalone.jar", hashcont, R, None,
         f"starts the standalone in {hashcont}"),
        ("a byte order mark is part of the first key", "java -jar openmrs-standalone.jar", bom, R, None,
         f"starts the standalone in {bom}"),
        ("an empty line ends a continued value", "java -jar openmrs-standalone.jar", blankafter, R, None,
         f"starts the standalone in {blankafter}"),
        # every item a loop's stated behaviour covers is reached, not only the first
        ("a quoted launch line, then the launch", "mvn install", om, quotedfirst, None, "pr-review session"),
        ("a standalone naming its data directory, then one that does not",
         f"cd {good} && java -jar openmrs-standalone.jar; cd {bare} && java -jar openmrs-standalone.jar", t, R, None,
         f"starts the standalone in {bare}"),
        ("a server naming its data directory, then one that does not", f"mvn jetty:run {D}=/x/; mvn jetty:run", om, R,
         None, "starts an OpenMRS server"),
        ("a server with no pom, then one in an OpenMRS project", f"(cd {nopom} && mvn jetty:run); mvn jetty:run", om,
         R, None, "starts an OpenMRS server"),
        ("an install that skips, then one that does not", "mvn install -Dmaven.install.skip=true; mvn install", om, R,
         None, "pr-review session"),
        ("a Maven run starting no server, then a server", "mvn clean; mvn jetty:run", om, R, None,
         "starts an OpenMRS server"),
        ("a missing settings file, then a global one naming a repository", f"mvn -s {t}/missing.xml -gs {with_repo} "
         "install", om, R, None, "builds or tests"),
        ("a line holding only a backslash, then an empty one, then vm_arguments", "java -jar openmrs-standalone.jar",
         bsempty, R, None, None),
        ("a wrapper's option taking no value, then one taking a value", "sudo -E -u me mvn install", om, R, None,
         "pr-review session"),
        ("a wrapper pinning 3.8 whose comment names 3.9 reads no MAVEN_ARGS", "./mvnw install", wrapped["said3.8.4"], R,
         {"MAVEN_ARGS": "-Dmaven.repo.local=/x"}, "pr-review session"),
        ("a wrapper pinning 3.9 whose comment names 3.8 reads MAVEN_ARGS", "./mvnw install", wrapped["said3.9.9"], R,
         {"MAVEN_ARGS": "-Dmaven.repo.local=/x"}, "builds or tests"),
        # which variable names the data directory for which start: a standalone's server JVM gets vm_arguments and
        # the Java option variables, never Maven's; user.home names it too, core's being its .OpenMRS
        ("MAVEN_OPTS naming the data directory does not reach a standalone", "java -jar openmrs-standalone.jar", bare,
         R, {"MAVEN_OPTS": f"{D}=/x/"}, f"starts the standalone in {bare}"),
        ("MAVEN_ARGS naming the data directory does not reach a standalone", "java -jar openmrs-standalone.jar", bare,
         R, {"MAVEN_ARGS": f"{D}=/x/"}, f"starts the standalone in {bare}"),
        ("MAVEN_OPTS naming the data directory does not reach the server class", "java -cp openmrs-standalone.jar "
         "org.openmrs.standalone.ApplicationController", bare, R, {"MAVEN_OPTS": f"{D}=/x/"}, "server class"),
        ("a server given user.home", "mvn jetty:run -Duser.home=/s", om, R, None, None),
        ("a server given user.home in MAVEN_OPTS", "mvn jetty:run", om, R, {"MAVEN_OPTS": "-Duser.home=/s"}, None),
        ("a server given user.home in MAVEN_ARGS", "mvn jetty:run", om, R, {"MAVEN_ARGS": "-Duser.home=/s"}, None),
        ("a server given user.home in JAVA_TOOL_OPTIONS", "mvn jetty:run", om, R,
         {"JAVA_TOOL_OPTIONS": "-Duser.home=/s"}, None),
        ("a server given user.home in .mvn/maven.config", "mvn jetty:run", homecfg, R, None, None),
        ("a server given user.home in .mvn/jvm.config", "mvn jetty:run", homejvm, R, None, None),
        ("a server given a blank user.home", "mvn jetty:run -Duser.home=", om, R, None, None),
        ("a server given the user's own home: named, as ~/.OpenMRS may be", "mvn jetty:run -Duser.home=$HOME", om, R,
         None, None),
        ("a server given a property that only starts with user.home's", "mvn jetty:run -Duser.homedir=/s", om, R,
         None, "starts an OpenMRS server"),
        ("a standalone whose vm_arguments give the server JVM a user.home", "java -jar openmrs-standalone.jar", homevm,
         R, None, None),
        ("a standalone given a user.home in JAVA_TOOL_OPTIONS", "java -jar openmrs-standalone.jar", bare, R,
         {"JAVA_TOOL_OPTIONS": "-Duser.home=/s"}, None),
        ("the launcher given user.home on its own command: the server JVM does not get it",
         "java -Duser.home=/s -jar openmrs-standalone.jar", bare, R, None, "a -D on this command does not reach it"),
        ("the server class given user.home among its JVM options", "java -Duser.home=/s -cp openmrs-standalone.jar "
         "org.openmrs.standalone.ApplicationController", bare, R, None, None),
        ("the server class given user.home in MAVEN_OPTS", "java -cp openmrs-standalone.jar "
         "org.openmrs.standalone.ApplicationController", bare, R, {"MAVEN_OPTS": "-Duser.home=/s"}, "server class"),
    ]
    failed = 0
    for name, command, cwd, transcript, env, refused in cases:
        try:
            got = hook(command, cwd, transcript, env)
            ok = got is None if refused is None else (got is not None and refused in got)
            detail = f"got {'nothing' if got is None else repr(got[:110])}"
        except Exception as ex:  # a crash fails the case
            ok, detail = False, f"crashed: {ex}"
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {detail}"))
    os.chmod(f"{lockedprops}/openmrs-runtime.properties", 0o644)  # readable again, so the folder can be removed
    for name, raw in (("stdin that is not JSON", "not json"), ("no command", '{"tool_input": {}}')):
        try:
            ok = hook(None, None, raw=raw) is None
        except Exception as ex:
            ok = False
            print(f"     {ex}")
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}: nothing, exit 0")
    # each refusal names its tool, installed beside these hooks, the way the tool's own usage gives it
    tools = (("the install refusal gives scratch-m2's usage", "mvn install", "scratch-m2",
              (r"^Usage: (scratch-m2 [^\[\n]*?) *\[", r"build with (-Dmaven\.repo\.local=DEST(?: -D[\w.]+=[^\s(]*)*)")),
             ("the server refusal gives omrs-rig's usage", "mvn jetty:run", "omrs-rig",
              (r"^Usage: (omrs-rig start [^\[\n]*?) *\[",)))
    for name, command, tool, forms in tools:
        try:
            with open(os.path.join(HERE, "..", "bin", tool)) as f:
                text = f.read()
            want = [re.search(form, text, re.M).group(1) for form in forms]
            got = hook(command, om, R)
            ok = got is not None and f"`~/.claude/bin/{want[0]}`" in got and all(w in got for w in want[1:])
            detail = f"want {want}, got {'nothing' if got is None else repr(got[-200:])}"
        except (OSError, AttributeError, RuntimeError) as ex:
            ok, detail = False, f"cannot read {tool}'s usage, or the hook crashed: {ex}"
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {detail}"))
    # a shell text read again with the same directory and variables is read once: the hook as hooks round 4 read it
    # took 31.8 s to read the first command and 28.3 s the second, past its 10 s timeout (2026-12-22); and the runs
    # of a text read again are added once, from a substitution too: added each time, 300 calls to a 400 KB script took
    # 40 s to judge on a busy machine, and judged once each, 10 to 18 s on a busier one (2026-12-22)
    write(f"{t}/loop/self.sh", "mvn install\n" + "echo x\n" * 100 + "bash self.sh\n" * 30)
    write(f"{t}/loop/wide.sh", "echo x\n" * 57000 + "mvn install\n")
    # and a text past the depth cut is not scanned: each set of variables makes it a text read anew
    write(f"{t}/loop/d1.sh", "bash d2.sh\n")
    write(f"{t}/loop/d2.sh", "bash d3.sh\n")
    write(f"{t}/loop/d3.sh", "mvn install\n" + "".join(f"X={k} bash wide.sh\n" for k in range(40)))
    costly = (("a script that runs itself 30 times is read within the timeout", "bash self.sh"),
              ("a 400 KB script past the depth cut, run with 40 sets of variables, is passed over within the timeout",
               "bash d1.sh"),
              ("a 400 KB script run 30 times is read within the timeout", "; ".join(["bash wide.sh"] * 30)),
              ("a 400 KB script run 300 times is judged within the timeout", "; ".join(["bash wide.sh"] * 300)),
              ("a 400 KB script run in 300 substitutions is judged within the timeout",
               "; ".join([": $(bash wide.sh)"] * 300)))
    for name, command in costly:
        began = time.monotonic()
        try:
            got = hook(command, f"{t}/loop", R)
            took = time.monotonic() - began
            ok, detail = got is not None and "pr-review session" in got and took < 10, f"{took:.1f} s, got {got!r:.80}"
        except Exception as ex:  # a crash, or no answer in 60 s
            ok, detail = False, f"crashed: {ex}"
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {detail}"))
    # a subagent's call: Claude Code hands the hook the session's transcript_path for it too, with the subagent's
    # agent_id, and keeps the subagent's own transcript at that path with .jsonl dropped, then
    # subagents/agent-<agent_id>.jsonl (the coordinator's probe, Claude Code 2.1.356, 2026-12-23; every subagent
    # transcript on record sat there). A subagent that launches pr-review in a
    # session whose transcript shows none is a review's: hooks round 10, after round 11's launch.
    def session(name, shows, agents):
        """A session's transcript, showing pr-review's launch or not, and its subagents' own, each showing it or not,
        or a folder in its place (None) or a file that cannot be read ("locked")."""
        path = write(f"{t}/subs/{name}.jsonl",
                     '{"type":"user","message":{"content":"hi"}}\n' + (LAUNCH if shows else ""))
        for agent, own in agents.items():
            mine = f"{t}/subs/{name}/subagents/agent-{agent}.jsonl"
            if own is None:
                os.makedirs(mine)
                continue
            write(mine, '{"type":"user","message":{"content":"go"}}\n' + (LAUNCH if own else ""))
            if own == "locked":
                os.chmod(mine, 0)
        return path
    # "None" names the file a main agent's call would be judged by were its missing agent_id read as a name
    other_s = session("other", False, {"a1": True, "a2": False, "a3": None, "a4": "locked", "None": True})
    review_s = session("review", True, {"b1": False, "b2": None, "b3": "locked"})
    subs = (  # (name, transcript, agent_id, refused)
        ("a subagent's call, its own transcript showing the launch and the session's none", other_s, "a1", True),
        ("the main agent's call there: no agent_id, so no subagent's transcript is read", other_s, None, False),
        ("another subagent's call there, its own transcript showing none", other_s, "a2", False),
        ("a subagent's call there, its own transcript missing: the session's verdict, none", other_s, "a9", False),
        ("a subagent's call there, a folder in its transcript's place: the session's verdict, none", other_s, "a3",
         False),
        ("a subagent's call there, its transcript unreadable: the session's verdict, none", other_s, "a4", False),
        ("a review's subagent's call, its own transcript showing none: the session's verdict", review_s, "b1", True),
        ("a review's subagent's call, its own transcript missing: the session's verdict", review_s, "b9", True),
        ("a review's subagent's call, a folder in its transcript's place: the session's verdict", review_s, "b2",
         True),
        ("a review's subagent's call, its transcript unreadable: the session's verdict", review_s, "b3", True),
    )
    for name, transcript, agent, refused in subs:
        try:
            got = hook("mvn install", om, transcript, None, agent=agent)
            ok = (got is not None and "pr-review session" in got) if refused else got is None
            detail = f"got {'nothing' if got is None else repr(got[:110])}"
        except Exception as ex:  # a crash, or a traceback on stderr, fails the case
            ok, detail = False, f"crashed: {ex}"
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {detail}"))
    for locked in (f"{t}/subs/other/subagents/agent-a4.jsonl", f"{t}/subs/review/subagents/agent-b3.jsonl"):
        os.chmod(locked, 0o644)  # readable again, so the folder left behind can be removed
    total = len(cases) + 2 + len(tools) + len(costly) + len(subs)
    if len(sys.argv) < 2:
        same = shared("review-guards.py") == shared("review-anchor-check.py") != ""
        total, failed = total + 1, failed + (not same)
        print(f"{'ok  ' if same else 'FAIL'} the shared command-reading text is the same in both review hooks")
    print(f"{total - failed} of {total} checks pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
