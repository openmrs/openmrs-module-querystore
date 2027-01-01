#!/usr/bin/env python3
"""PreToolUse(Bash) hook for pr-review sessions, with two rules, both added 2026-12-22 from that day's mining of 74
pr-review sessions, and rule 1's builds and test runs on 2026-12-24. Each refuses one shape of command and says how to
run it instead. Neither applies in a session whose transcript does not show pr-review launched in it: a user message, or
the entry that lists a session's invoked skills, whose text opens with that skill's "Base directory for this skill"
line. pr-review-short, a shorter text the owner can start in its place, counts as pr-review here (2027-01-01). A review
started another way, as one handed the skill as a GitHub link was (2026-12-22 mining), shows no such line and is not
recognised. A review's subagents are held to both rules, since Claude Code hands the hook the session's own transcript
for a subagent's Bash call too, and so is a subagent that launches pr-review where the session's shows none,
read from its own transcript: the transcript_path minus .jsonl, then subagents/agent-<agent_id>.jsonl (a probe with
Claude Code 2.1.356, 2026-12-23).

1. An OpenMRS server, or a Maven build of an OpenMRS project, started with no data directory of its own. Such a server
   logs to ~/.OpenMRS/openmrs.log, which the user's own servers write, and rolls the file when it starts: on
   2026-12-12 (UTC) a review's rig, a copy of a 3.7.0 standalone started with `java -jar openmrs-standalone.jar`, did
   that, and the openmrs.1.log it replaced was lost.
   Core's OpenmrsUtil.getApplicationDataDirectoryAsFile reads the system property and, when that is blank, the
   application_data_directory runtime property, never an environment variable of that name; that rig's
   openmrs-runtime.properties set the runtime property to appdata, as the 3.7.0 standalone's own does, and it logged
   to ~/.OpenMRS all the same. So only a -D counts. It refuses:
   - a standalone started through its launcher, org.openmrs.standalone.Bootstrap, the jar's Main-Class: `-jar` on an
     openmrs-standalone jar after a `java` word, under any wrapper; the launcher's class started by `java` itself; or a
     run-on-unix.sh or run-on-mac.sh the hook does not read (sourced, not executable or not on disk), taken as the one
     the standalone ships, `java -jar openmrs-standalone.jar` with no cd, run where the command runs it (a script the
     hook reads is judged by what it runs). The hook reads such a start as the standalone's own code does (f588fc9;
     hooks round 12, checked against that code on 66 folders and against java.util.Properties on 4,545 texts):
     - the launcher names its runtime properties <name>-runtime.properties after the first .war file in tomcat/webapps
       beside its jar, else the last folder there, else openmrs (StandaloneUtil.getContextName; the 3.8.0 standalone
       ships openmrs.war);
     - it reads the first it can open of that file in its JVM's current folder, the command's, the file
       <NAME>_RUNTIME_PROPERTIES_FILE names, and <user.home>/.OpenMRS/<name>-runtime.properties, user.home being what
       its JVM options and the Java option variables give, else the passwd entry's home, which Java 21 gave it whatever
       $HOME said (OpenmrsUtil.getRuntimeProperties), and reads it as java.util.Properties does (java_properties);
     - it starts the server JVM, `java <vm_arguments> -cp <its jar's name>
       org.openmrs.standalone.ApplicationController`, in that same folder with its own environment
       (Bootstrap.java:101-113), so a -D on the launcher does not reach it, and that JVM reads its runtime properties
       the same way, named after that folder's WAR, with the user.home vm_arguments and those variables give
       (ApplicationController.java:76);
     - so a launcher that opens no file, or reads one holding a malformed Unicode escape, starts nothing, and one run
       from a folder holding no file of its jar's name starts no server (the 3.8.0 launcher's server JVM found no class
       there): the hook lets those through.
     The rest are refused where the server JVM gets OPENMRS_APPLICATION_DATA_DIRECTORY and user.home in neither
     vm_arguments nor a JAVA_TOOL_OPTIONS, JDK_JAVA_OPTIONS or _JAVA_OPTIONS the command passes on. With the rig's own
     appdata named there, a copy of that standalone held its own appdata/openmrs.log from 14 s and left ~/.OpenMRS's
     two logs untouched (2026-12-22);
   - the standalone's server class, org.openmrs.standalone.ApplicationController, started by `java` itself with
     neither among its JVM options nor those variables: it reads its runtime properties as the launcher's server JVM
     does, named after the WAR beside its jar and looked for from the folder the command runs in;
   - either of those, whatever its options and those variables give, where the launcher's lookup or its server JVM's
     reaches the user's own ~/.OpenMRS, the file there or not, as the hook does not open it: the server would start on
     that file's settings, the database and ports among them, and may write its ports back to it
     (StandaloneUtil.setPortsAndMySqlPassword; hooks round 11). A -Duser.home on the launcher moves where the launcher
     looks, not where its server JVM does;
   - an `mvn`, `mvnw` or `mvnDebug` (which runs mvn) with a jetty goal that runs the server in Maven's own JVM (run,
     run-war, run-exploded, deploy-war, start; Jetty 12's jetty-ee10-maven-plugin and its kin by their coordinates too),
     a cargo goal that starts its container (run, start, restart: openmrs-core's README gives `cargo:run`, and its
     webapp's pom runs Tomcat embedded, in Maven's JVM), or a Tomcat plugin's run, run-war or run-war-only, which run
     Tomcat in Maven's JVM too (openmrs-core 2.8.x's webapp pom configures tomcat7-maven-plugin), in a project whose pom
     names openmrs (the pom the first -f gives, in any of its forms, as Maven 3.9.10 took it), unless that run defines
     the property or user.home: on its command line, in the MAVEN_OPTS, MAVEN_ARGS or Java option variables it gets,
     or in the .mvn/maven.config or jvm.config of the nearest folder holding a .mvn, the one Maven's launcher reads,
     where a maven.config line opening with # is a comment, as Maven 3.9.10 took one (2026-12-22). MAVEN_ARGS counts
     only where the run's Maven reads it, as bin/mvn does from 3.9 on and 3.8.4's never did: mvn, taken as this
     machine's 3.9.10, and an mvnw whose .mvn/wrapper/maven-wrapper.properties, in the nearest folder at or above its
     own holding a .mvn, pins 3.9 or later in its distributionUrl, a comment naming another aside (appointments pins
     3.8.4; hooks round 12). A wrapper whose properties are not on disk, one the same command clones included, is
     taken as not reading it. A container Cargo starts in a JVM of its own, an installed one, does not get Maven's
     properties, yet a -D on Maven passes it too;
   - an `mvn`, `mvnw` or `mvnDebug` with a goal that builds or tests the project (a lifecycle phase from compile on,
     test, package, verify, install and deploy among them, or a surefire or failsafe goal, by prefix or by coordinates)
     in a project whose pom names openmrs, as for a Maven server, unless the run defines the property or user.home where
     a test JVM it forks gets it (reaches_tests): its command line, MAVEN_ARGS where its Maven reads it, the nearest
     .mvn's maven.config, or a Java option variable (JDK_JAVA_OPTIONS only from Java 9 on). A forked test saw each from
     every one of those places and from neither MAVEN_OPTS nor jvm.config, which give only Maven's own JVM (surefire
     3.2.5, Maven 3.9.10, 2026-12-24). Builds and test runs with no flag rolled ~/.OpenMRS/openmrs.log on 2026-11-02,
     2026-11-03, 2026-11-10 and 2026-11-24 (core/probes-write-to-dot-openmrs, as hooks round 7 relayed it). It is judged
     after rule 2, so an install naming neither is refused for its repository. Not covered: a build whose pom is not on
     disk when the hook reads the command, as in a worktree or clone the same command makes, or whose folder is named
     through a variable the hook cannot resolve, a loop's among them (both on record, 2026-12-24); and goals outside
     that list that may start OpenMRS code (openmrs-sdk:build, site, exec:java, liquibase:update, compiler:compile,
     pitest's, the phases before compile). Refused all the same: a run that gives its tests the directory another way
     (-DargLine, a pom's systemPropertyVariables or argLine, forkCount=0 with MAVEN_OPTS), or that builds nothing
     (failsafe:verify, mvn -v test or mvn test --help). A build that runs no tests (a compile, -DskipTests) is
     refused too, as pr-review's build bullet asks for the flag on every mvn; hooks round 7 relayed that the log was
     rolled at compile time too, which was not checked here.
   Naming any directory passes, ~/.OpenMRS included, and a blank one names none: core took a blank property as unset
   (isNotBlank, read 2026-12-23), so `-DOPENMRS_APPLICATION_DATA_DIRECTORY=` is refused. Any user.home passes,
   blank or $HOME's alike: core makes <user.home>/.OpenMRS its data directory, and the current folder's .OpenMRS for a
   blank one (core 2.8.10, from the 3.8.0 standalone's WAR; hooks round 12). Where each start's property or user.home
   counts (hooks round 12; review-guards-test.py pins each place):
     the launcher      vm_arguments, and the Java option variables the command passes on; not the launcher's own
                       options, nor MAVEN_OPTS or MAVEN_ARGS, which only bin/mvn reads
     the server class  its JVM options before the class, and the Java option variables
     a Maven server    its arguments, MAVEN_OPTS, MAVEN_ARGS where its Maven reads it, the Java option variables, and
                       the nearest .mvn's maven.config and jvm.config
     a Maven build     its arguments, MAVEN_ARGS where its Maven reads it, the Java option variables, and the nearest
                       .mvn's maven.config; not MAVEN_OPTS or jvm.config
   A bare -D is
   blank where a JVM reads it (a java's options, vm_arguments, MAVEN_OPTS, the Java option variables, jvm.config) and
   "true", a directory, where Maven does (its arguments, MAVEN_ARGS, maven.config), as Java and Maven 3.9.10 took them
   (2026-12-23). Of two in one of those places the last counts, as both took it; where the property is named in more
   than one, a directory named in any passes. Servers that Tomcat's scripts, Docker or the OpenMRS SDK (openmrs-sdk:run)
   start are not covered, though reviews on record start all three. Nor is a jetty:run-forked server, in a JVM of its
   own. Outside a review, a server on ~/.OpenMRS is the owner's own setup: on 2026-12-23 the
   Maven starts on record that this rule would refuse elsewhere were 7, from three openmrs-core development sessions.
2. A review's `mvn install` into the shared repository. pr-review builds with -Dmaven.repo.local=<scratch>, since a
   SNAPSHOT another build installed makes a result say nothing about the PR; until now that rule was prose only. It
   refuses an `mvn`, `mvnw` or `mvnDebug` with a goal that writes to the local repository, an execution id after `@`
   included: the install and deploy phases, the install and deploy plugins' own goals (install:install,
   install:install-file, deploy:deploy, deploy:deploy-file) and the OpenMRS SDK's build, by prefix or by coordinates.
   Another plugin's goal of such a name, as openmrs-sdk:deploy, is none, and invoker:install, which writes there unless
   its pom gives it a repository of its own, is not covered. It lets the run through when it names maven.repo.local or
   user.home where rule 1 looks for its property, or when the settings file its first -s or its first -gs gives, one in
   MAVEN_ARGS before one on the command line where its Maven reads MAVEN_ARGS, holds a localRepository neither
   commented out nor blank: Maven 3.9.10 used each of those places over ~/.m2/repository, read no second -s, and took
   a commented, an empty and a blank one as none (2026-12-22), and it read the settings file a -s or -gs in MAVEN_ARGS
   gave, the -s there over a later one (2026-12-23, hooks round 8). A user.home named where rule 1 looks moved the
   repository to its .m2/repository, and a blank one stopped Maven, which could not create /.m2/repository (Maven
   3.9.10, 2026-12-23, hooks round 11). A -s or -gs in .mvn/maven.config is not read, so an install whose
   settings file is named only there is refused, a false refusal: Maven 3.9.10 read a -s there (2026-12-23, hooks
   round 8). A settings file it cannot read names none, so an install whose first -s or -gs gives a file that is
   missing, or that the same command writes, is refused; Maven 3.9.10 stopped on a missing one (2026-12-22). An install
   or deploy phase, or install:install, also passes when the run sets maven.install.skip true wherever Maven reads it
   and nowhere sets it otherwise (skips_install): Maven 3.9.10 then wrote nothing to the local repository, for the
   deploy phase too (2026-12-22). install-file has no such skip.

Both read the program behind env (with its options, -S and -C included), sudo, timeout, nice, nohup, time, command,
exec, caffeinate, setsid, arch and stdbuf; join a line continued with a backslash; drop comments; end a word at an
unquoted redirection, as bash does (`mvn install>log`, `mvn $M>log`), unless the word is a descriptor's number
(`2>log`), and take >| as the > it is, not a pipe; end a cd with the subshell it ran in; take as assignments NAME=VALUE,
NAME+=VALUE (appended to what NAME held), the arrays NAME=(...) and NAME+=(...), where a command starts or after a
keyword (`then M=x`), and what export, declare, typeset, readonly and, in a command that defines a function, local
assign; split an unquoted word that is exactly $NAME or ${NAME}, where the command assigned NAME, into the words of its
value, as bash does (`M="-o -Dmaven.repo.local=/s"; mvn $M install` names the repository, and
`MVN='mvn -o'; $MVN install` runs mvn); and read as commands `sh -c` strings, heredocs fed to a shell (to `bash -s` too,
whose operands are then its arguments), a command substituted with $(...) or backquotes (inside double quotes, one
that ends on its line, and none after one that does not), run before the
command whose word holds it and not ending it, with the command's variables, exported or not, and arrays, as bash's
subshell has them, and the script a shell runs: `bash FILE` or `sh FILE`, each o or O in its options taking a value as
bash's do (`bash -euo pipefail FILE`), or FILE run by its path when it is executable and its #! names sh, bash, zsh,
dash or ksh (through env too) or it has none. Those five are the shells read, each reading -c, -s, a file, standard
input, - and -- as bash does on this Mac, and bash's --rcfile and --init-file take a value as -o does (hooks round 6). A
script that a heredoc fed to `cat >` or `tee` wrote earlier in the command is read as written, any other from disk:
reviews on record ran 30 installs through such scripts (2026-12-23). That text is read as the command gives it, an
unquoted heredoc's unexpanded, though bash expands its variables and backslashes as it writes the file: a line there
ending in two backslashes, which bash writes as one that continues the line, ends the command, so an install continued
that way is not seen, nor a repository named that way (43 review commands on record held such a line in an unquoted
heredoc, and halving its backslashes, as bash writes them, changed the verdict on none under the rules of 2026-12-23;
the build rule refuses one of them though it names the data directory). A variable inside a longer word, or one the
command did not assign, stays one word. A substitution that does not end on its line, holds a
heredoc or nests more than 20 deep is read as a subshell that ends the command holding it. A shell the command starts
does not get the command's variables as bash's does: a `sh -c` string is expanded with every variable the command
assigned, where a single-quoted one in bash sees only those it exported, and a heredoc or a script a shell runs with
none, where bash's sees those it exported, so an install naming its repository only through such a variable is refused.
Their reading is a model of the shell's, so a form it does not model may be misread either way. Instances, not a
complete list: a variable taken away by `unset`, `env -u` or `env -i` still counts as set; `set -a` and
`set -o allexport` are not read; a redirection before a wrapper or an assignment hides what follows it
(`2>log nohup mvn install` runs no install for them); a wrapper's options run together where the last takes a value
are misread (`env -iu X mvn install` runs X for them); `$'...'` and `$"..."` are read as written (below); and a cd is
taken as done where it is written, even one that fails, runs in the background or a pipe, or sits in a function not
called. Of the commands on record that reach one of these, 464 in reviews and 69 their subagents ran, a copy reading
each as bash does changed the verdict on none under the rules of 2026-12-23, whether or not the session's own
MAVEN_ARGS, MAVEN_OPTS or JAVA_TOOL_OPTIONS names the repository and the data directory, nor the posts
review-anchor-check.py finds (2026-12-23, hooks round 10; three of the 464 in reviews that subagents launched).
Neither sees a command in a script it does not read (one sourced, fed on standard input, written or appended to another
way, made executable by the command, gone from disk, or over 1 MiB), a path built from a variable the command does not
assign, a loop's among them (`for d in rig; do (cd $d && java -jar openmrs-standalone.jar); done`), a command
substituted inside double quotes across lines, around a heredoc or after either, a program, goal or option a
substitution prints, or a path one prints in whole or in part
(`D=$(pwd)/rig; cd "$D" && java -jar openmrs-standalone.jar`), the arguments a function is called with or a script is
run with (`"$@"`, `$1`: a function's body is read
where it is defined and a script's from its file, both without them), a command run through eval, builtin, trap, bash
4's coproc or another builtin or keyword that runs a command it is given, command, exec and time aside
(`builtin command mvn install`, `trap 'mvn install' EXIT`), through xargs, by mvnd, or by a shell other than those five
(csh and tcsh, the others this Mac's /etc/shells lists), one another program starts
(`perl -e 'exec @ARGV' mvn jetty:run`, or python3's os.execvp: reviews on record start servers that way), a
script the command writes that a script it runs runs in turn (a script is read as the command wrote
it only where the command itself runs it, and one run from another script is read from disk), one more than three
shells, scripts or substitutions deep, or a command it cannot split, and both let through anything else they cannot
read (a settings file aside: rule 2), a rig created and started in one command included. And text in a heredoc
inside a double-quoted $(...) may be read as commands where it holds a double quote, so a comment saying
`"run `mvn test` first"` there is refused as a test run. So a Maven run with a word in a
goal's place that is wholly an unquoted substitution, one that `MAVEN_ARGS=$(...)` gives included (or
`MAVEN_ARGS="$(...)"`: bin/mvn splits the value either way), is let through: a
review's build named its repository only in options a sourced function printed, and over every command in this machine's
transcripts the change let through two commands it refused before, both from blind runs (2026-12-23). Such a word in
double quotes, a `"$@"` or a variable the command does not assign is taken as a goal, so
`bash c.sh -Dmaven.repo.local=/s`, where c.sh runs `mvn "$@" install`, is refused. Replayed with no environment, nine
review commands were refused for one, scripts gone from disk aside, each a $MAVEN_ARGS in a review that a subagent
launched in a session pool-run started, whose own MAVEN_ARGS named the repository: given that MAVEN_ARGS, the hook
refuses none of them (2026-12-23). The hook gets the session's environment: on Claude Code 2.1.356 two other
hooks, pipeline-rm-shape.py and gh-run-wait-guard.py, carried the session's MAVEN_ARGS (hooks round 12). Both read a
command's words as they stand where the shell would expand
them further than the $NAME, ${NAME}, ${NAME:?...} and ${NAME?...} (the last two never split into words), ~, arrays
and substitutions above: a parameter expansion with another operator
(`${NAME:-x}`, `${NAME:+x}` and their kin), a brace expansion, a glob, a `$'...'` or `$"..."` string, read as a `$`
before a quoted one, or a process substitution, which ends the command
where it stands. So `MVN=${MVN:-mvn}; $MVN install` runs no mvn for them, `mvn {clean,install}` and
`mvn > >(tee log) install` no install, and `java -jar openmrs-standalone*.jar` no standalone, while
`mvn install ${M2:+-Dmaven.repo.local=$M2}` and `mvn install > >(tee log) -Dmaven.repo.local=/s` are refused (hooks
round 5). A `$'...'` or `$"..."` string goes wrong both ways: `mvn $'install'` and `mvn $"install"` run no install for
them, and `mvn $'-Dmaven.repo.local=/s' install` is refused. Nor do they read a heredoc's operator as the
shell does: a `<<` before a word opening with a letter, _, a
quote or a backslash is read as one, in $((...)) or ((...)) too, and the lines after it, to one that is that word, as
its body, while a `<<` before any other word, a digit say, is read as none, so the lines after `cat <<1` are commands. A
Maven run's own arguments are read as Maven 3.9.10 read them, through commons-cli's GnuParser (maven_cli): `-file P`,
`-f=P` and `-fP` give the pom P and `-fail-at-end` none, `-Uinstall` runs install, and a -D after `--` is a goal
(2026-12-22). Where the run's Maven reads MAVEN_ARGS (rule 1), its words are read before the run's own, as bin/mvn
passes them, so `MAVEN_ARGS=install mvn` installs: Maven 3.9.10 ran a goal given only there, and built the pom a -f
there gave over a later -f's (2026-12-23, hooks round 7). An option that Maven does not know, where it stops, is read as
one taking no value. A text a shell runs is read once for each directory and set of variables it runs with, so a script
that runs itself is not read again (hooks round 4: one that ran itself 30 times took 31.8 s to read), and the runs it
gives are among the command's once however often it runs, from a substitution too (300 calls to a 400 KB script took
40 s to judge on a busy machine, 2026-12-22), one run standing for them where it runs again, so that
review-anchor-check.py keeps the order of what they do (hooks round 5); a command that still takes longer than the
hook's timeout to read runs unchecked, such as one running many scripts that each run the same large one, or one holding
a word of a megabyte, which shlex splits in time growing faster than the word's length (1 MiB took 11.1 s, hooks round
5; the longest Bash command in this machine's transcripts had 65,151 characters, 2026-12-23).
Tests: review-guards-test.py beside this file.
"""
import json
import os
import pwd
import re
import shlex
import sys

DATA_DIR = "OPENMRS_APPLICATION_DATA_DIRECTORY"
REPO = "maven.repo.local"
SKIP = "maven.install.skip"
HOME = "user.home"  # Maven's local repository is its .m2/repository, and core's data directory its .OpenMRS
EXECUTION = r"(?:@[\w.\-]+)?$"
SERVER = re.compile(r"(?:^|:)(?:jetty(?:(?:-ee\d+)?-maven-plugin)?(?::[\w.\-]+)?:(?:run|run-war|run-exploded|deploy-war"
                    r"|start)"
                    r"|cargo(?:-maven[23]-plugin)?(?::[\w.\-]+)?:(?:run|start|restart)"
                    r"|tomcat[67]?(?:-maven-plugin)?(?::[\w.\-]+)?:(?:run|run-war|run-war-only))" + EXECUTION)
# The goals that write to the local repository: the install and deploy phases, the goals of Maven's own install and
# deploy plugins, and the OpenMRS SDK's build, which runs `clean install` into the session's local repository (sdk
# e846c97, Build.buildProject); by prefix or by coordinates, whose group and version may be any text, a substitution's
# included. Another plugin's goal of such a name, as openmrs-sdk:deploy, which copies a built artifact into an SDK
# server, is none.
INSTALL = re.compile(r"^(?:install|deploy)" + EXECUTION
                     + r"|^(?:[^:]+:)?(?:maven-)?(?:install(?:-plugin)?(?::[^:]+)?:install(?:-file)?"
                     + r"|deploy(?:-plugin)?(?::[^:]+)?:deploy(?:-file)?)" + EXECUTION
                     + r"|^(?:[^:]+:)?openmrs-sdk(?:-maven-plugin)?(?::[^:]+)?:build" + EXECUTION)
# The goals maven.install.skip leaves writing nothing to the local repository: the install and deploy phases (Maven
# 3.9.10, 2026-12-22) and install:install, whose skip it is; install-file has none
SKIPPED = re.compile(r"^(?:install|deploy)" + EXECUTION
                     + r"|(?:^|:)(?:maven-)?install(?:-plugin)?(?::[\w.\-]+)?:install" + EXECUTION)
STANDALONE_JAR = re.compile(r"(?:^|/)openmrs-standalone[\w.\-]*\.jar$")
CONTROLLER = "org.openmrs.standalone.ApplicationController"
BOOTSTRAP = "org.openmrs.standalone.Bootstrap"  # the launcher, the jar's Main-Class (3.7.0)
RUN_SCRIPTS = ("run-on-unix.sh", "run-on-mac.sh")
SHIPPED = "openmrs-standalone.jar"  # what the standalone's run-on-unix.sh starts: `java -jar openmrs-standalone.jar`
JAVA_VARS = ("JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "_JAVA_OPTIONS")
MAVEN_VARS = ("MAVEN_OPTS", "MAVEN_ARGS") + JAVA_VARS
# Maven 3.9.10's own options, as its CLIManager defines them: each short name with its long one, those taking a value
# first (--color, -emp and -ep may go without one; --color and --raw-streams have no short name)
MAVEN_OPTIONS = {name: (pair[0], valued) for pairs, valued in (
    ((("b", "builder"), ("D", "define"), ("emp", "encrypt-master-password"), ("ep", "encrypt-password"), ("f", "file"),
      ("gs", "global-settings"), ("gt", "global-toolchains"), ("l", "log-file"), ("P", "activate-profiles"),
      ("pl", "projects"), ("rf", "resume-from"), ("s", "settings"), ("t", "toolchains"), ("T", "threads"),
      ("color", "color")), True),
    ((("am", "also-make"), ("amd", "also-make-dependents"), ("B", "batch-mode"), ("C", "strict-checksums"),
      ("c", "lax-checksums"), ("cpu", "check-plugin-updates"), ("e", "errors"), ("fae", "fail-at-end"),
      ("ff", "fail-fast"), ("fn", "fail-never"), ("h", "help"), ("itr", "ignore-transitive-repositories"),
      ("llr", "legacy-local-repository"), ("N", "non-recursive"), ("npr", "no-plugin-registry"),
      ("npu", "no-plugin-updates"), ("nsu", "no-snapshot-updates"), ("ntp", "no-transfer-progress"), ("o", "offline"),
      ("q", "quiet"), ("raw-streams", "raw-streams"), ("U", "update-snapshots"), ("up", "update-plugins"),
      ("v", "version"), ("V", "show-version"), ("X", "debug")), False)) for pair in pairs for name in pair}
# Programs that only print, match or read their arguments: a `-jar` among them starts nothing.
READS_ONLY = {"echo", "printf", "grep", "egrep", "fgrep", "rg", "ag", "pgrep", "pkill", "kill", "killall", "ps", "cat",
              "less", "more", "head", "tail", "sed", "awk", "ls", "which", "type", "whereis", "wc", "jq", "lsof", "git",
              "gh", "test", "[", "file", "stat"}
# A launch opens a text with this line; a mention inside other text does not count.
REVIEW = re.compile(rb'"(?:text|content)":"Base directory for this skill: [^"\\]*/skills/pr-review(?:-short)?\\n')
LAUNCH = re.compile(r"Base directory for this skill: [^\n]*/skills/pr-review(?:-short)?\n")
# The goals that run a project's code in Maven's JVM or in a test JVM it forks: a lifecycle phase from compile on,
# test, package, verify, install and deploy among them, and the surefire and failsafe goals, by prefix or coordinates
BUILD = re.compile(r"^(?:compile|process-classes|test-compile|process-test-classes|test|prepare-package|package"
                   r"|pre-integration-test|integration-test|post-integration-test|verify|install|deploy)" + EXECUTION
                   + r"|^(?:[^:]+:)?(?:maven-)?(?:surefire|failsafe)(?:-plugin)?(?::[^:]+)?:(?:test|integration-test"
                   + r"|verify)" + EXECUTION)

# ---- Reading a Bash command: the same text is in review-anchor-check.py and review-guards.py; change both. ----
PUNCT = ";&|()\n"
ASSIGN = re.compile(r"^([A-Za-z_]\w*)(\+?)=(.*)$", re.S)  # NAME=VALUE, or NAME+=VALUE, which appends
VAR = re.compile(r"\$(?:\{([A-Za-z_]\w*)(?::?\?[^}]*)?\}|([A-Za-z_]\w*))")
ARRAY = re.compile(r"\$\{([A-Za-z_]\w*)\[[@*]\]\}")  # a whole array, "${NAME[@]}"
HEREDOC = re.compile(r"<<(-?)[ \t]*((?=['\"\\A-Za-z_])(?:'[^'\n]*'|\"[^\"\n]*\"|\\[^\n]|[^\s;&|()<>'\"\\])+)")
DUP = "\x01"  # stands for the & of 2>&1 or &>file, which would otherwise end the command
REDIRECT = re.compile(r"^(\d*|\x01)(>>|>\||>|<>|<<<|<)(\x01?)(.*)$", re.S)
DOC = re.compile(r"^__HEREDOC_(\d+)__$")
SPLIT = "\x02"  # marks an unquoted word that is exactly $NAME or ${NAME}, which the shell splits into words
WHOLE = re.compile(r"\$(?:\{[A-Za-z_]\w*\}|[A-Za-z_]\w*)(?=[ \t\n;&|()<>]|\\\n|$)")
SUBST = "\x03"  # brackets a command substituted into a word, its text in hex: the shell runs it before the command
QUOTED = "\x04"  # brackets one substituted inside double quotes, whose output stays one word
SUBSTS = re.compile("[\x03\x04]([0-9a-f]*)[\x03\x04]")
DECLARES = ("export", "declare", "typeset", "readonly", "local")  # builtins that assign, or export, in the shell
FUNCTION = re.compile(r"(?:^|[\s;&|(){}])(?:function\s+[\w\-]+|[A-Za-z_][\w\-]*\s*\(\s*\))\s*[{(]")
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "fi", "done", "esac"}
HEADS = {"for", "case", "select"}  # a loop's or a case's first line runs nothing
SHELLS = ("sh", "bash", "zsh", "dash", "ksh")  # each reads -c, a file, - and -- as bash does (hooks round 6)
# Programs that run the command after them, with those of their options that take a separate value.
TIMEOUT = {"-s", "--signal", "-k", "--kill-after"}
WRAPPERS = {"env": {"-u", "--unset", "-C", "--chdir", "-P", "-S", "--split-string", "-L", "-U"}, "nohup": set(),
            "command": set(), "setsid": set(), "caffeinate": {"-t", "-w"}, "exec": {"-a"},
            "time": {"-o", "--output", "-f", "--format"}, "timeout": TIMEOUT, "gtimeout": TIMEOUT,
            "nice": {"-n", "--adjustment"}, "arch": {"-arch", "-e", "-d"},
            "stdbuf": {"-i", "-o", "-e", "--input", "--output", "--error"},
            "sudo": {"-u", "--user", "-g", "--group", "-C", "--close-from", "-D", "--chdir", "-h", "--host", "-p",
                     "--prompt", "-r", "--role", "-t", "--type", "-U", "--other-user", "-T", "--command-timeout"}}


def unquote(word):
    """The delimiter a heredoc's word stands for: the word with its quotes and backslashes taken out."""
    return re.sub(r"'([^']*)'|\"([^\"]*)\"|\\(.)", lambda m: next(g for g in m.groups() if g is not None), word)


def scan(command):
    """(the command as the shell reads it: continued lines joined, comments dropped, each >| written >, each heredoc's
    operator replaced by the word __HEREDOC_<k>__ and its body cut out, SPLIT put before each unquoted word that is
    exactly $NAME or ${NAME}, a redirection's target excepted, and each $(...) or `...` outside single quotes that
    closes() ends on its line replaced by its text in hex between two SUBSTs, or two QUOTEDs inside double quotes (none
    there after one there it cannot end), a $((...)) by none, and a SUBST or QUOTED an outer shell left in the command
    (`sh -c "$(...)"`) made one as the double quotes around it here say, and left as it is inside single quotes;
    each heredoc as (quoted, body), in order)."""
    out, docs, pending = [], [], []
    i, n, quote, start, lost = 0, len(command), None, True, False
    while i < n:
        ch = command[i]
        if quote == "'":
            out.append(ch)
            quote = None if ch == "'" else quote
            i += 1
            continue
        if ch == "\\":
            if not command.startswith("\\\n", i):
                out.append(command[i:i + 2])
                start = False
            i += 2
            continue
        if ch in (SUBST, QUOTED):  # an outer shell's substitution (`sh -c "..."`): split as this shell's quotes say
            out.append(QUOTED if quote else SUBST)
            start, i = False, i + 1
            continue
        opens = ch == "`" or command.startswith("$(", i)
        j = closes(command, i) if opens and not (quote and lost) else -1
        # past a double-quoted one it cannot end may come a heredoc's text, where a backquote is text: read none there
        lost = lost or (opens and quote == '"' and j < 0)
        if j > 0:  # a substitution that ends on its line: its text, to run before the command, and no word break
            body = "" if command.startswith("$((", i) else command[i + 2:j - 1] if ch == "$" else command[i + 1:j - 1]
            # in a backquote \\, \` and \$ stand for the character, and \" too inside double quotes (bash 5.3.20)
            body = re.sub(r'\\([\\`$"])' if quote else r"\\([\\`$])", r"\1", body) if ch == "`" else body
            mark = QUOTED if quote else SUBST
            out.append(mark + body.encode().hex() + mark)
            start, i = False, j
            continue
        if quote == '"':
            out.append(ch)
            quote = None if ch == '"' else quote
            i += 1
            continue
        if ch in "'\"":
            out.append(ch)
            quote, start, i = ch, False, i + 1
            continue
        if ch == "#" and start:
            j = command.find("\n", i)
            i = n if j < 0 else j
            continue
        if ch == "`":
            out.append(" ; ")
            start, i = True, i + 1
            continue
        if ch == "&" and ((out and out[-1][-1] in "<>") or command.startswith("&>", i)):
            if not start and command.startswith("&>", i):  # &> ends the word before it, digits too (bash 5)
                out.append(" ")
            out.append(DUP)
            start, i = False, i + 1
            continue
        if command.startswith("<<<", i):
            out.append("<<<" if start or descriptor(out) else " <<<")
            start, i = False, i + 3
            continue
        m = HEREDOC.match(command, i) if command.startswith("<<", i) else None
        if m:
            pending.append((unquote(m.group(2)), m.group(1) == "-", bool(re.search(r"['\"\\]", m.group(2)))))
            out.append(f" __HEREDOC_{len(docs) + len(pending) - 1}__ ")
            start, i = False, m.end()
            continue
        m = WHOLE.match(command, i) if ch == "$" and start and not (out and out[-1][-1] in "<>") else None
        if m:
            out.append(SPLIT + m.group(0))
            start, i = False, m.end()
            continue
        if ch in "<>" and not start and not descriptor(out):  # a redirection ends the word before it, as in bash
            out.append(" ")
        out.append(ch)
        i += 2 if command.startswith(">|", i) else 1  # >| writes as > does (it overrides noclobber): its | is no pipe
        start = ch in " \t\n;&|()<>"
        if ch == "\n":
            for delim, strip, quoted in pending:
                body = []
                while i < n:
                    j = command.find("\n", i)
                    line, i = (command[i:], n) if j < 0 else (command[i:j], j + 1)
                    if (line.lstrip("\t") if strip else line) == delim:
                        break
                    body.append(line)
                docs.append((quoted, "".join(b + "\n" for b in body)))
            pending = []
    docs.extend((quoted, "") for _, _, quoted in pending)
    return "".join(out), docs


def descriptor(out):
    """Whether the word scanned last, back to an unquoted blank or operator character, is a file descriptor's number,
    or the & of &>: a < or > right after it is part of its redirection (`2>log`), not the end of a word."""
    word = ""
    for piece in reversed(out):
        if len(piece) == 1 and piece in " \t\n;&|()<>":
            break
        word = piece + word
    return word == DUP or re.fullmatch("[0-9]+", word) is not None


def closes(command, i, level=0):
    """Just past the end of the $(...), $((...)) or `...` that opens at command[i], when it ends on that line and holds
    no heredoc nor substitutions nested more than 20 deep; else -1. Quotes, backslashes and the substitutions inside it
    are stepped over."""
    n = len(command)
    if level > 20:
        return -1
    if command[i] == "`":
        j = i + 1
        while j < n and command[j] not in "`\n":
            j += 2 if command[j] == "\\" else 1
        return j + 1 if j < n and command[j] == "`" and "<<" not in command[i:j].replace("<<<", "") else -1
    depth, j, quote = 0, i + 1, None
    while j < n and command[j] != "\n":
        ch = command[j]
        if quote == "'":
            quote = None if ch == "'" else quote
        elif ch == "\\":
            j += 1
        elif ch == "`" or command.startswith("$(", j):
            k = closes(command, j, level + 1)
            if k < 0:
                return -1
            j = k
            continue
        elif quote == '"':
            quote = None if ch == '"' else quote
        elif ch in "'\"":
            quote = ch
        elif command.startswith("<<<", j):
            j += 2
        elif command.startswith("<<", j):
            return -1
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return -1


def tokens(text):
    """(is a separator, token) for each token of the scanned text; None when it cannot be split."""
    lex = shlex.shlex(text, posix=True, punctuation_chars=PUNCT)
    lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
    try:
        return [(t != "" and set(t) <= set(PUNCT), t) for t in lex]
    except ValueError:
        return None


def expand(word, st):
    """The word with $NAME, ${NAME}, ${NAME:?...} and ${NAME?...} replaced where the command assigned NAME, $HOME, $PWD
    and $OLDPWD too, in the text of each command substituted into it as well, which the shell runs with them then (the
    file `"$(cat $S/body.md)"` reads), and a leading ~ expanded."""
    def value(m):
        name = m.group(1) or m.group(2)
        known = {"HOME": os.path.expanduser("~"), "PWD": st["here"], "OLDPWD": st["prev"]}
        return st["assigned"].get(name, known.get(name, m.group(0)))

    def inner(m):
        try:
            body = bytes.fromhex(m.group(1)).decode()
        except ValueError:
            return m.group(0)
        return m.group(0)[0] + VAR.sub(value, body).encode().hex() + m.group(0)[-1]
    word = VAR.sub(value, SUBSTS.sub(inner, word))
    return os.path.expanduser(word) if word.startswith("~") else word


READ = {}  # what shell() read: each text a shell runs, by its directory, environment and depth


def walk(command, cwd, env, depth=0, state=None):
    """Each simple command the command runs, in order, as a dict: here (its directory), prog, args, redirects
    ((operator, target, whether it duplicates a descriptor)), env (what it gets), docs (the heredocs fed to it) and read
    (whether it is a shell whose commands follow it among the runs). It follows cd, pushd and popd, undoing them where a
    subshell ends, keeps the arrays it assigns (`NAME=(...)`, and `NAME+=(...)` onto them) for `"${NAME[@]}"`, splits an
    unquoted $NAME or ${NAME} it assigned into words, and reads `sh -c` strings, heredocs fed to a shell, the scripts a
    shell runs (script()) and the commands substituted into a command's words as commands: a substitution is a subshell
    walked from `state`, the command's own, so it has the command's variables, exported or not, and arrays, and gives
    none back. None when it cannot be split, or lies more than three shells, scripts or substitutions deep. The runs
    of a text a shell runs again in the same directory, with the same variables, at the same depth are among them
    once, and where it runs again one run stands for them, with prog "" and their list as `again`, so the order of
    what they do is kept (hooks round 5)."""
    if depth > 3:
        return None
    text, docs = scan(command)
    toks = tokens(text)
    if toks is None:
        return None
    runs, saved, words, array = [], [], [], None
    st = {"here": cwd, "prev": cwd, "assigned": {}, "exported": set(), "dirs": [], "arrays": {}, "scripts": {},
          "function": FUNCTION.search(text) is not None,  # whether `local` can assign: only in a function
          "added": {}}  # by id, each list of runs shell() gave that `runs` holds: a text read again adds it once
    if state is not None:  # a substitution: a copy of the shell's state, the scripts it wrote shared, as files are
        st.update(prev=state["prev"], assigned=dict(state["assigned"]), exported=set(state["exported"]),
                  dirs=list(state["dirs"]), arrays=dict(state["arrays"]), scripts=state["scripts"],
                  function=st["function"] or state["function"], added=state["added"])  # its runs join the shell's
    for separator, tok in toks + [(True, "\n")]:
        m = ASSIGN.match(words[-1]) if array is None and words and separator and tok.startswith("(") else None
        if m and not m.group(3):  # NAME=( ... ): its words, over lines too, are the array's and run nothing
            array, tok = (m.group(1), list(st["arrays"].get(m.group(1), [])) if m.group(2) else []), tok[1:]
            words.pop()
        if array is not None:
            if not separator:
                array[1].extend(expand(w, st) for w in split([tok], st))
                continue
            if ")" not in tok:
                continue
            st["arrays"][array[0]], array, tok = array[1], None, tok[tok.index(")") + 1:]
        if not separator:
            words.append(tok)
            continue
        if words:
            simple(words, st, env, docs, runs, depth)
            words = []
        for ch in tok:
            if ch == "(":
                saved.append(dict(st, assigned=dict(st["assigned"]), exported=set(st["exported"]),
                                  dirs=list(st["dirs"]), arrays=dict(st["arrays"])))
            elif ch == ")" and saved:
                st = saved.pop()
    return runs


def simple(words, st, env, docs, runs, depth):
    """Read one simple command into `runs`, after the commands substituted into its words, or into `st` when it only
    assigns or changes directory."""
    for w in words:
        for body in SUBSTS.findall(w):
            runs.extend(walk(bytes.fromhex(body).decode("utf-8", "replace"), st["here"], env, depth + 1, st) or [])
    prefix, i = {}, 0
    while i < len(words) and ASSIGN.match(words[i]):
        name, value = assignment(words[i], st)
        prefix[name] = value
        i += 1
    words = words[:i] + split(words[i:], st)
    if i == len(words):
        st["assigned"].update(prefix)
        return
    rest, chdir, wrapped = list(words[i:]), None, False
    while rest:
        m = ASSIGN.match(rest[0])
        if rest[0] == "function":  # a function's head, `function NAME`: its body follows
            rest = rest[2:]
            continue
        if rest[0] in HEADS:
            return
        if rest[0] in KEYWORDS or m:
            if m:
                name, value = assignment(rest[0], st)
                prefix[name] = value
            rest.pop(0)
            continue
        name = os.path.basename(expand(rest[0], st))
        if name not in WRAPPERS:
            break
        rest.pop(0)
        wrapped = True
        if name == "env" and rest[:1] == ["-"]:
            rest.pop(0)
        while rest and rest[0].startswith("-") and len(rest[0]) > 1:
            o = rest.pop(0)
            key, eq, value = o.partition("=")
            if name == "command" and o in ("-v", "-V"):
                return  # it prints how a name would run and runs nothing
            if o in WRAPPERS[name] and rest:
                key, value = o, rest.pop(0)
            elif not (eq and key.startswith("--") and key in WRAPPERS[name]):
                continue
            if name == "env" and key in ("-S", "--split-string"):
                try:
                    rest = shlex.split(expand(value, st)) + rest
                except ValueError:
                    return
            elif (name, key) in (("env", "-C"), ("env", "--chdir"), ("sudo", "-D"), ("sudo", "--chdir")):
                chdir = expand(value, st)
        if name in ("timeout", "gtimeout") and rest:
            rest.pop(0)
    if not rest and not wrapped:  # only assignments after a keyword, as in `then M=x`: they assign, as at the start
        st["assigned"].update(prefix)
        return
    if rest and rest[0] in DECLARES and (rest[0] != "local" or st["function"]):  # bash refuses local outside one
        flags = "".join(w[1:] for w in rest[1:] if w.startswith("-"))
        unexport = rest[0] == "export" and "n" in flags  # export -n takes the export away
        for w in (w for w in rest[1:] if not w.startswith(("-", "+"))):
            a = assignment(w, st)
            if a:
                st["assigned"][a[0]] = a[1]
            if unexport:
                st["exported"].discard(a[0] if a else w)
            elif rest[0] == "export" or "x" in flags:
                st["exported"].add(a[0] if a else w)
        return
    words = []
    for w in rest:
        a = ARRAY.fullmatch(w)
        words.extend(st["arrays"][a.group(1)] if a and a.group(1) in st["arrays"] else [expand(w, st)])
    plain, redirects, fed = [], [], []
    k = 0
    while k < len(words):
        w, d, r = words[k], DOC.match(words[k]), REDIRECT.match(words[k])
        k += 1
        if d:
            fed.append(docs[int(d.group(1))])
        elif r:
            target = r.group(4)
            if not target and not r.group(3) and k < len(words) and not DOC.match(words[k]):
                target, k = words[k], k + 1
            redirects.append((r.group(2), target, bool(r.group(3))))
        else:
            plain.append(w)
    if not plain:
        if redirects:  # a group's redirection, or one with no command, still writes its target
            runs.append({"here": st["here"], "prog": "", "args": [], "redirects": redirects, "env": dict(env),
                         "docs": fed, "read": False})
        return
    prog, args = plain[0], plain[1:]
    if prog in ("cd", "pushd", "popd"):
        if prog == "popd":
            if st["dirs"]:
                st["prev"], st["here"] = st["here"], st["dirs"].pop()
            return
        to = [a for a in args if a == "-" or not a.startswith("-")]
        new = st["prev"] if to[:1] == ["-"] else (os.path.join(st["here"], to[0]) if to else os.path.expanduser("~"))
        if prog == "pushd":
            st["dirs"].append(st["here"])
        st["prev"], st["here"] = st["here"], os.path.normpath(new)
        return
    here = os.path.normpath(os.path.join(st["here"], chdir)) if chdir else st["here"]
    got = environment(st, env)
    got.update(prefix)
    run = {"here": here, "prog": prog, "args": args, "redirects": redirects, "env": got, "docs": fed, "read": False}
    runs.append(run)
    name = os.path.basename(prog)
    for op, target, dup in redirects:  # a file written now holds the heredoc cat writes whole, or what is not read
        if not dup and op in (">", ">|", ">>", "<>"):
            whole = op in (">", ">|") and name == "cat" and args in ([], ["-"]) and fed
            st["scripts"][os.path.normpath(os.path.join(here, target))] = fed[-1][1] if whole else None
    if name == "tee":
        for a in args:
            if not a.startswith("-"):
                st["scripts"][os.path.normpath(os.path.join(here, a))] = (
                    fed[-1][1] if fed and not {"-a", "--append"} & set(args) else None)
    inner = []
    if name in SHELLS:
        flags, operand = shell_operand(args)
        inner = [operand] if "c" in flags and operand is not None else []
        if (operand is None and "n" not in flags) or ("s" in flags and not set(flags) & set("cn")):
            inner = [body for _, body in fed]  # its standard input: with -s, its operands are its arguments
        elif operand is not None and not set(flags) & set("cn"):
            inner = [script(os.path.join(here, operand), st, False)]
    elif "/" in prog:
        inner = [script(os.path.join(here, prog), st, True)]
    read = [shell(text, here, got, depth + 1) if text is not None else None for text in inner]
    run["read"] = bool(read) and None not in read  # its commands are among the runs
    for r in read:
        if r and id(r) not in st["added"]:  # a text read again gives the very list it gave, which `runs` holds
            st["added"][id(r)] = r
            runs.extend(r)
        elif r:  # so one run stands for its runs where it runs again
            runs.append(dict(run, prog="", args=[], redirects=[], docs=[], read=False, again=r))


def shell(text, here, env, depth):
    """walk() of a text a shell runs, read once for each directory, environment and depth it runs at: a script run
    again, by itself too, is not read again (hooks round 4: one that ran itself 30 times took 31.8 s to read)."""
    key = (text, here, frozenset(env.items()), depth)
    if key not in READ:
        READ[key] = walk(text, here, env, depth)
    return READ[key]


def assignment(word, st):
    """(NAME, value) for a word that assigns NAME=VALUE, or NAME+=VALUE onto what the command gave NAME; else None. A
    substitution in the value is bracketed as one outside double quotes: an assignment splits neither kind, so
    `X="$(c)"` gives what `X=$(c)` does, and the expansion that later reads the value decides how it splits."""
    m = ASSIGN.match(word)
    if m is None:
        return None
    value = expand(m.group(3), st).replace(QUOTED, SUBST)
    return m.group(1), (st["assigned"].get(m.group(1), "") + value if m.group(2) else value)


def environment(st, env):
    """What a program the command runs next gets: its environment, and what the command assigned and exported."""
    got = dict(env)
    got.update({k: v for k, v in st["assigned"].items() if k in st["exported"] or k in env})
    return got


def script(path, st, by_path):
    """The text of the script a shell runs from `path`: what a heredoc fed to cat or tee wrote there earlier in the
    command, else the file as it is now. A script run by its path is read only when it is an executable file whose #!
    names a shell, or that has no #!, which the shell then runs itself. None when it cannot be read, is over 1 MiB, or
    the command wrote it in a way this does not read."""
    path = os.path.normpath(path)
    if path in st["scripts"]:
        text = st["scripts"][path]
    else:
        try:
            if not os.path.isfile(path) or by_path and not os.access(path, os.X_OK):
                return None
            with open(path, "rb") as f:
                data = f.read((1 << 20) + 1)
        except OSError:
            return None
        if len(data) > 1 << 20 or b"\0" in data[:1024]:
            return None
        text = data.decode("utf-8", "replace")
    head = (text or "").split("\n", 1)[0]
    if by_path and head.startswith("#!"):
        words = [os.path.basename(w) for w in head[2:].split()]
        words = [w for w in words[1:] if not w.startswith("-")] if words[:1] == ["env"] else words
        if not words or words[0] not in SHELLS:
            return None
    return text


def split(words, st):
    """The words, each unquoted $NAME or ${NAME} the command assigned replaced by its value's words, split at blanks as
    the shell splits it (an empty value gives none), and the mark taken off the others."""
    out = []
    for w in words:
        m = VAR.fullmatch(w, 1) if w.startswith(SPLIT) else None
        if m is None:
            out.append(w)
        elif (m.group(1) or m.group(2)) in st["assigned"]:
            out.extend(x for x in re.split(r"[ \t\n]+", st["assigned"][m.group(1) or m.group(2)]) if x)
        else:
            out.append(w[1:])
    return out


def shell_operand(args):
    """(a shell's single-letter options run together, its first operand or None). Each o or O in a group of them takes
    the next argument as its value, in order, as bash's do (`-euo pipefail`), and a lone - ends them as -- does: bash
    5.3 and 3.2, sh and zsh 5.9 read `bash -` from standard input and ran FILE in `bash - FILE` (2026-12-23). bash's
    --rcfile and --init-file take the next argument as their value too: bash 5.3 and 3.2 and sh ran -c and FILE after
    `--rcfile F` and after `--init-file F`, and zsh, dash and ksh refused both and ran nothing (hooks round 6)."""
    k, flags = 0, ""
    while k < len(args) and args[k][:1] in "-+" and args[k] not in ("-", "--"):
        group = "" if args[k].startswith("--") else args[k][1:]
        flags += group
        k += 1 + group.count("o") + group.count("O") + (args[k] in ("--rcfile", "--init-file"))
    if k < len(args) and args[k] in ("-", "--"):
        k += 1
    return flags, (args[k] if k < len(args) else None)
# ---- end of the shared text ----


def maven_cli(args):
    """(each option as (its short name, else its long one; its value or None), in order; the goals) as Maven 3.9.10
    read an argument list, through commons-cli's GnuParser: -name is --name, -name=X and --name=X give the option X,
    and -nX gives a one-letter option n X or, where n takes no value, makes X a goal; an option taking a value takes the
    next word unless that is an option, and every word after -- is a goal. A word Maven takes as no option of its own,
    where it stops, is taken as an option taking no value: an mvnw's other Maven may know it."""
    def known(word):  # the option a word names with one - or -- taken off, as commons-cli's Options looks one up
        return MAVEN_OPTIONS.get(word[2:] if word.startswith("--") else word[1:] if word.startswith("-") else word)
    tokens = []
    for k, a in enumerate(args):
        if a == "--":
            tokens += args[k:]
            break
        name = a[2:] if a.startswith("--") else a[1:]
        if not a.startswith("-") or a == "-" or known(name):
            tokens.append(a)
        elif "=" in name and known(name[:name.index("=")]):
            tokens += [a[:a.index("=")], a[a.index("=") + 1:]]
        elif known(a[:2]):
            tokens += [a[:2], a[2:]]
        else:
            tokens.append(a)
    options, goals, j = [], [], 0
    while j < len(tokens):
        t = tokens[j]
        if t == "--":
            goals += [w for w in tokens[j + 1:] if w != "--"]
            break
        if t.startswith("-") and t != "-":
            name, valued = known(t) or (t, False)
            value = None
            if valued and j + 1 < len(tokens) and not (tokens[j + 1].startswith("-") and known(tokens[j + 1])):
                j += 1
                value = tokens[j]
            options.append((name, value))
        else:
            goals.append(t)
        j += 1
    return options, goals


def maven_words(r):
    """The words a Maven run reads as its arguments: those of MAVEN_ARGS where its Maven reads it (reads_maven_args),
    then the run's own, as bin/mvn puts them. maven_runs and settings_repository read these same words."""
    return (r["env"].get("MAVEN_ARGS", "").split() if reads_maven_args(r) else []) + r["args"]


def maven_runs(runs):
    """(run, the pom it builds or None, goals) for each mvn or mvnw run, its words (maven_words) read by maven_cli. The
    pom is the first -f's, in any of its forms, as Maven 3.9.10 took it, one in MAVEN_ARGS over one on the command
    line."""
    for r in runs:
        if os.path.basename(r["prog"]) not in ("mvn", "mvnw", "mvnDebug"):  # mvnDebug runs mvn, waiting for a debugger
            continue
        options, goals = maven_cli(maven_words(r))
        poms = [v for name, v in options if name == "f" and v is not None]
        yield r, (poms[0] if poms else None), goals


def printed(goals):
    """Whether a word Maven takes as a goal is wholly what a command substituted outside double quotes prints, which
    may be options neither rule sees, the repository's or the data directory's among them (hooks round 3: a review's
    build did that)."""
    return any(SUBSTS.fullmatch(g) and g[0] == SUBST for g in goals)


def shown(words):
    """The words joined as the command wrote them, each substituted command put back as $(...)."""
    return " ".join(SUBSTS.sub(lambda m: "$(" + bytes.fromhex(m.group(1)).decode("utf-8", "replace") + ")", w)
                    for w in words)


def definitions(args):
    """Each NAME=VALUE, or bare NAME, an argument list defines with -D, in order, read as Maven reads its own
    (maven_cli): a JVM, which takes only -DNAME and -DNAME=VALUE, reads those the same."""
    return [v for name, v in maven_cli(args)[0] if name == "D" and v is not None]


def defines(args, bare="true"):
    """The names an argument list defines with -D, or Maven's --define; the data directory's only when the last value
    the list gives it is not blank, since core took a blank one as none
    (OpenmrsUtil.getApplicationDataDirectoryAsFile, isNotBlank). A bare -DNAME gives `bare`: "true" where Maven reads
    it, as Maven 3.9.10 did, and "" where a JVM does, as Java did (2026-12-23). A blank maven.repo.local still counts:
    Maven 3.9.10 took it as the current directory, not ~/.m2/repository (2026-12-23). So does a blank user.home, on
    which Maven 3.9.10 stopped (2026-12-23, hooks round 11)."""
    names, last = set(), None
    for d in definitions(args):
        name, eq, value = d.partition("=")
        names.add(name)
        last = (value if eq else bare) if name == DATA_DIR else last
    return names - {DATA_DIR} if last is not None and not last.strip() else names


def in_vars(name, r, variables):
    """Whether the variables, of those named, that this run gets define `name`: MAVEN_ARGS as Maven reads it, the rest
    as a JVM does."""
    return any(name in defines(r["env"].get(v, "").split(), "true" if v == "MAVEN_ARGS" else "") for v in variables)


def base_dir(r):
    """The folder whose .mvn/ Maven reads for this run: the nearest one, at or above the -f directory or the run's own,
    that holds a .mvn folder, as the mvn script finds it (MAVEN_BASEDIR overrides)."""
    if r["env"].get("MAVEN_BASEDIR"):
        return r["env"]["MAVEN_BASEDIR"]
    d, args = r["here"], r["args"]
    for k, a in enumerate(args[:-1]):
        if a in ("-f", "--file"):
            p = os.path.join(r["here"], args[k + 1])
            d = p if os.path.isdir(p) else os.path.dirname(p)
            break
    d = os.path.normpath(d)
    while not os.path.isdir(os.path.join(d, ".mvn")):
        if d == os.path.dirname(d):
            return None
        d = os.path.dirname(d)
    return d


def mvn_config(r, f):
    """The words of the .mvn/<f> Maven reads for this run; none when there is none. A maven.config line opening with #
    is a comment: Maven 3.9.10 dropped it (MavenCli; 2026-12-22), and a 3.8.4 one stopped on it. bin/mvn drops no
    jvm.config line, and the JVM stopped on a # (2026-12-22)."""
    d = base_dir(r)
    if d is None:
        return []
    try:
        with open(os.path.join(d, ".mvn", f), errors="replace") as fh:
            text = fh.read()
    except OSError:
        return []
    if f == "maven.config":
        text = "\n".join(line for line in re.split(r"\r\n|\r|\n", text) if not line.startswith("#"))
    return text.split()


def configured(r, name, files):
    """Whether the .mvn config files Maven reads for this run name `name`."""
    return any(name in defines(mvn_config(r, f), "true" if f == "maven.config" else "") for f in files)


def settings_repository(r):
    """Whether the settings file the run takes with its first -s, or its first -gs, of its words (maven_words, so one in
    MAVEN_ARGS before one on the command line) names a localRepository: one outside a comment and not blank, as Maven
    3.9.10 read it (it took a commented, an empty and a blank one as ~/.m2/repository, and a second -s as no settings
    file, 2026-12-22). A -s or -gs in .mvn/maven.config is not read (hooks round 8)."""
    options = maven_cli(maven_words(r))[0]
    for key in ("s", "gs"):
        f = next((v for name, v in options if name == key and v is not None), None)
        try:
            text = open(os.path.join(r["here"], f), errors="replace").read() if f else ""
        except OSError:
            continue
        if re.search(r"<localRepository>\s*[^\s<]", re.sub(r"<!--.*?-->", "", text, flags=re.S)):
            return True
    return False


def skips_install(r):
    """Whether this Maven run sets maven.install.skip true in every place Maven reads it and in one at least: its
    arguments, MAVEN_ARGS (where its Maven reads it) and .mvn/maven.config, where Maven reads a bare -D as true, and the
    JVM options MAVEN_OPTS, the Java option variables and .mvn/jvm.config, where a bare -D is empty. So did Maven
    3.9.10, which read TRUE as true, yes and an empty value as false, and the last of two settings over the first
    (2026-12-22)."""
    def values(args, bare):
        return [d.split("=", 1)[1] if "=" in d else bare for d in definitions(args) if d.split("=", 1)[0] == SKIP]
    args = r["env"].get("MAVEN_ARGS", "").split() if reads_maven_args(r) else []
    found = (values(r["args"] + args + mvn_config(r, "maven.config"), "true")
             + values([w for v in ("MAVEN_OPTS",) + JAVA_VARS for w in r["env"].get(v, "").split()]
                      + mvn_config(r, "jvm.config"), ""))
    return bool(found) and all(v.lower() == "true" for v in found)


def reads_maven_args(r):
    """Whether this run's Maven reads MAVEN_ARGS, as bin/mvn does from Maven 3.9 on and the 3.8.4 one never did: mvn,
    taken as the 3.9.10 on this machine, does; an mvnw only when the .mvn/wrapper/maven-wrapper.properties it reads, in
    the nearest folder at or above its own that holds a .mvn, pins 3.9 or later: the version in its distributionUrl,
    the file read as java.util.Properties reads it (java_properties), as the wrapper's jar does (3.1.1's
    WrapperExecutor), so a comment naming another is none; the script-only wrapper (3.3.2) reads it with a shell loop,
    which gave the same distributionUrl for each of the 19 such files under ~/Projects (hooks round 12)."""
    if os.path.basename(r["prog"]) != "mvnw":
        return True
    d = os.path.normpath(os.path.dirname(os.path.join(r["here"], r["prog"])))
    while not os.path.isdir(os.path.join(d, ".mvn")) and d != os.path.dirname(d):
        d = os.path.dirname(d)
    try:
        with open(os.path.join(d, ".mvn", "wrapper", "maven-wrapper.properties"), errors="replace") as f:
            pinned = (java_properties(f.read()) or {}).get("distributionUrl", "")
    except OSError:
        return False
    m = re.search(r"apache-maven-(\d+)\.(\d+)", pinned)
    return bool(m) and (int(m.group(1)), int(m.group(2))) >= (3, 9)


def named(name, r):
    """Whether this Maven run defines `name`: on its command line, in the variables it gets, or in its .mvn files."""
    variables = MAVEN_VARS if reads_maven_args(r) else tuple(v for v in MAVEN_VARS if v != "MAVEN_ARGS")
    return (name in defines(r["args"]) or in_vars(name, r, variables)
            or configured(r, name, ("maven.config", "jvm.config")))


def reaches_tests(name, r):
    """Whether this Maven run defines `name` where a test JVM it forks gets it too: on its command line, in MAVEN_ARGS
    where its Maven reads it, in its .mvn's maven.config, or in a Java option variable, which every JVM it starts
    reads (JDK_JAVA_OPTIONS only from Java 9 on). MAVEN_OPTS and jvm.config give only Maven's own JVM: a forked test
    saw the property from each of the first four and from neither of those two (surefire 3.2.5, Maven 3.9.10,
    2026-12-24)."""
    variables = tuple(v for v in MAVEN_VARS if v != "MAVEN_OPTS" and (v != "MAVEN_ARGS" or reads_maven_args(r)))
    return name in defines(r["args"]) or in_vars(name, r, variables) or configured(r, name, ("maven.config",))


def standalone_starts(runs):
    """(run, the jar or None, the JVM options before the class or -jar, whether it is the server class) for each
    standalone a run starts: through its launcher, `-jar` on an openmrs-standalone jar after a `java` word or the
    launcher's class with the first standalone jar on its classpath, or its server class with that jar; and a
    run-on-unix.sh or run-on-mac.sh the hook does not read, sourced, not executable or not on disk, taken as the one
    the standalone ships (SHIPPED)."""
    starts = []
    for r in runs:
        words, name = [r["prog"]] + r["args"], os.path.basename(r["prog"])
        java = next((k for k, w in enumerate(words) if os.path.basename(w) == "java"), None)
        found = None
        if java is not None and name not in READS_ONLY:
            for k in range(java + 1, len(words)):
                if words[k] == "-jar":
                    if k + 1 < len(words) and STANDALONE_JAR.search(words[k + 1]):
                        found = (words[k + 1], words[java + 1:k], False)
                    break
                if words[k] in (CONTROLLER, BOOTSTRAP):
                    jars = [p for w in words[java + 1:k] for p in w.split(":") if STANDALONE_JAR.search(p)]
                    found = (jars[0] if jars else None, words[java + 1:k], words[k] == CONTROLLER)
                    break
        if found is None:
            flags, operand = shell_operand(r["args"])
            script = r["prog"] if name in RUN_SCRIPTS else None
            if name in SHELLS and not set(flags) & set("cns"):
                script = operand
            if name in (".", "source"):
                script = r["args"][0] if r["args"] else None
            if script and os.path.basename(script) in RUN_SCRIPTS and not r["read"]:
                found = (SHIPPED, [], False)
        if found is not None:
            starts.append((r,) + found)
    return starts


def property_lines(text):
    """The logical lines of a properties text, as java.util.Properties' LineReader takes them (JDK 21): a natural line
    ends at a line feed, a carriage return or both; the blanks (space, tab, form feed) opening one are dropped, and a
    line left empty is none; one whose first character is # or ! is a comment; one ending in an odd number of
    backslashes goes on in the next, that backslash and the next line's opening blanks dropped, though an empty next
    line ends it and a # opening it is text; a backslash ending the text, or its last line, is dropped."""
    lines, line, i, n = [], [], 0, len(text)
    skip, joined, odd = True, False, False
    while i < n:
        c = text[i]
        i += 1
        if skip:
            if c in " \t\f" or c in "\r\n" and not joined:
                continue
            skip = joined = False
        if not line and c in "#!":
            while i < n and text[i] not in "\r\n":
                i += 1
            skip = True
            continue
        if c not in "\r\n":
            line.append(c)
            odd = c == "\\" and not odd
            continue
        if not line:
            skip = True
            continue
        if i == n:  # the text ends with this line: a backslash ending it is dropped, even where none is left
            return lines + ["".join(line[:-1] if odd else line)]
        if odd:
            line.pop()
            skip = joined = True
            odd = False
            if c == "\r" and text[i:i + 1] == "\n":
                i += 1
            continue
        lines.append("".join(line))
        line, skip = [], True
    if line:
        lines.append("".join(line[:-1] if odd else line))
    return lines


def unescape(s):
    """A key or value with its escapes read, as Properties.loadConvert reads them: a backslash, u and four hex digits
    are that character; one before t, r, n or f a tab, carriage return, line feed or form feed; one before anything
    else that thing. ValueError on a malformed unicode escape, where load throws."""
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        i += 1
        if c != "\\":
            out.append(c)
            continue
        c = s[i]
        i += 1
        if c == "u":
            digits = s[i:i + 4]
            if len(digits) < 4 or any(d not in "0123456789abcdefABCDEF" for d in digits):
                raise ValueError("malformed unicode escape")
            out.append(chr(int(digits, 16)))
            i += 4
        else:
            out.append({"t": "\t", "r": "\r", "n": "\n", "f": "\f"}.get(c, c))
    return "".join(out)


def java_properties(text):
    """The keys and values java.util.Properties.load(Reader) reads from a text (JDK 21; checked against it on 4,545
    texts, hooks round 12), a key's last value standing: each logical line (property_lines) is split where its key ends,
    at the first =, : or blank no backslash escapes, the blanks after it dropped with one = or : among them if a blank
    ended the key, and both sides unescaped. None where load throws, on a malformed unicode escape, after which the
    standalone reads no properties at all (OpenmrsUtil.getRuntimeProperties returns null)."""
    props = {}
    try:
        for line in property_lines(text):
            k, n, sep, odd = 0, len(line), False, False
            start = n
            while k < n:
                c = line[k]
                if c in "=:" and not odd:
                    start, sep = k + 1, True
                    break
                if c in " \t\f" and not odd:
                    start = k + 1
                    break
                odd = c == "\\" and not odd
                k += 1
            while start < n and line[start] in " \t\f=:":
                if line[start] in "=:":
                    if sep:
                        break
                    sep = True
                start += 1
            props[unescape(line[:k])] = unescape(line[start:])
    except ValueError:
        return None
    return props


def vm_tokens(value):
    """The server JVM's options a vm_arguments value gives, as Bootstrap.addTokens splits it: trimmed of every
    character up to the space, as String.trim does, then split at runs of space, tab, line feed, vertical tab, form
    feed and carriage return, empty words dropped. No value gives none: the launcher's default
    (Bootstrap.java:102) names neither the data directory nor user.home."""
    if value is None:
        return []
    return [w for w in re.split(r"[ \t\n\x0b\f\r]+", value.strip("".join(map(chr, range(33))))) if w]


def context_name(base):
    """The name the standalone whose jar is in `base` gives its runtime properties, <name>-runtime.properties, as
    StandaloneUtil.getContextName does on the first call: of base/tomcat/webapps's entries, in the order the file system
    lists them (Java's listFiles and os.listdir gave the same on 40 random folders, hooks round 12), the first file
    ending .war, without that ending; else the last folder; else openmrs, OpenmrsUtil.getRuntimeProperties' name for
    none."""
    webapps, name = os.path.join(base, "tomcat", "webapps"), "openmrs"
    try:
        entries = os.listdir(webapps)
    except OSError:
        return name
    for entry in entries:
        path = os.path.join(webapps, entry)
        if os.path.isfile(path):
            if entry.endswith(".war"):
                return entry[:-len(".war")]
        elif os.path.isdir(path):
            name = entry
    return name


def homes():
    """The user's own home folders: $HOME's and the passwd entry's, the one Java gives user.home unless told another
    (2026-12-23: Java 21 ignored $HOME)."""
    out = [os.path.expanduser("~")]
    try:
        out.append(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:
        pass
    return out


def own(path):
    """Whether a path is in the user's own .OpenMRS folder, under either of their homes."""
    folder = os.path.realpath(os.path.dirname(path))
    return any(folder == os.path.realpath(os.path.join(h, ".OpenMRS")) for h in homes())


def tilde(path):
    """A path as a refusal shows it, a home of the user's (homes()) written ~."""
    for h in homes():
        h = h.rstrip("/")
        if h and path.startswith(h + "/"):
            return "~" + path[len(h):]
    return path


def jvm_property(name, options, env):
    """The value a JVM started with these options in this environment gives the system property `name`, or None: of
    JAVA_TOOL_OPTIONS, JDK_JAVA_OPTIONS, its own options and _JAVA_OPTIONS, the last to define it decides, and within
    one its last definition, as Java 21 took them (2026-12-23); a bare -D is blank."""
    value = None
    for words in (env.get("JAVA_TOOL_OPTIONS", "").split(), env.get("JDK_JAVA_OPTIONS", "").split(), options,
                  env.get("_JAVA_OPTIONS", "").split()):
        for d in definitions(words):
            key, eq, v = d.partition("=")
            if key == name:
                value = v if eq else ""
    return value


def runtime_properties(name, here, env, home):
    """(the path, its text) of the runtime properties the standalone reads by `name`, as
    OpenmrsUtil.getRuntimeProperties looks for them: <name>-runtime.properties in its JVM's current folder (here), then
    the file the variable <NAME>_RUNTIME_PROPERTIES_FILE in env names, then <home>/.OpenMRS/<name>-runtime.properties,
    the first it can open. The text is None where it opens none, with the last path it tried, and for a path in the
    user's own .OpenMRS (own()), which is not opened."""
    tries = [f"{name}-runtime.properties", env.get(name.upper() + "_RUNTIME_PROPERTIES_FILE"),
             f"{home}/.OpenMRS/{name}-runtime.properties"]
    for t in (t for t in tries if t is not None):
        path = os.path.normpath(os.path.join(here, t))
        if own(path):
            return path, None
        try:
            with open(path, "rb") as f:
                return path, f.read().decode("utf-8", "replace")
        except OSError:
            continue
    return path, None


def user_home(options, env):
    """The user.home a JVM gets (jvm_property): the passwd entry's home where nothing names one."""
    named = jvm_property(HOME, options, env)
    return homes()[-1] if named is None else named


def own_data_dir(options, r):
    """Whether a JVM started with these options, and the Java option variables the run gets, names a data directory of
    its own: the property, not blank (defines), or user.home, whose .OpenMRS core makes its data directory
    (OpenmrsUtil.getApplicationDataDirectoryAsFile: core 2.8.10 made <user.home>/.OpenMRS, and the current folder's
    .OpenMRS for a blank one, 2026-12-23), in any of those places."""
    return any(name in defines(options, "") or in_vars(name, r, JAVA_VARS) for name in (DATA_DIR, HOME))


def pom_of(here, pom):
    """(the pom's text, its directory), or (None, None) when there is none to read."""
    path = os.path.join(here, pom or "")
    if os.path.isdir(path):
        path = os.path.join(path, "pom.xml")
    try:
        with open(path, errors="replace") as f:
            return f.read(), os.path.dirname(path)
    except OSError:
        return None, None


def launched(entry):
    """Whether a transcript entry is the launch of pr-review or pr-review-short: a user message's text, or a listed
    invoked skill's content, opening with its base-directory line."""
    if entry.get("type") == "user":
        c = (entry.get("message") or {}).get("content")
        texts = [c] if isinstance(c, str) else [x.get("text") for x in c or [] if isinstance(x, dict)
                                                 and x.get("type") == "text"]
    elif entry.get("type") == "attachment" and (entry.get("attachment") or {}).get("type") == "invoked_skills":
        texts = [s.get("content") for s in entry["attachment"].get("skills") or [] if isinstance(s, dict)]
    else:
        return False
    return any(isinstance(t, str) and LAUNCH.match(t) for t in texts)


def shows_launch(transcript):
    """Whether a transcript shows pr-review was launched in it; one that cannot be read shows nothing."""
    try:
        with open(transcript, "rb") as f:
            for line in f:
                if b"Base directory for this skill: " in line and REVIEW.search(line):
                    try:
                        if launched(json.loads(line)):
                            return True
                    except (ValueError, AttributeError):
                        pass
    except (OSError, TypeError):
        pass
    return False


def a_review(transcript, agent=None):
    """Whether the session's transcript shows pr-review was launched in it, or, for a subagent's call (agent, the
    agent_id Claude Code hands the hook with it), that subagent's own transcript does: transcript with .jsonl dropped,
    then subagents/agent-<agent>.jsonl."""
    if shows_launch(transcript):
        return True
    return (isinstance(transcript, str) and transcript.endswith(".jsonl") and isinstance(agent, str)
            and shows_launch(os.path.join(transcript[:-len(".jsonl")], "subagents", f"agent-{agent}.jsonl")))


ROLLS = ("would log to ~/.OpenMRS/openmrs.log, which the user's own servers write, and roll that file when it "
        "starts (a review's rig did on 2026-12-12, and the openmrs.1.log it replaced was lost)")
LOST = "so it " + ROLLS


def standalone_refusal(r, jar, options, server):
    """Why a standalone start is refused, or None, by what the standalone's own code reads (standalone f588fc9): the
    launcher reads its runtime properties (context_name, runtime_properties, java_properties) and starts the server
    JVM, `java <vm_arguments> -cp <its jar's name> org.openmrs.standalone.ApplicationController`, in its own current
    folder (Bootstrap.java:101-113), where that JVM reads them again (ApplicationController.java:76); the server class
    started by `java` itself reads them as that JVM does."""
    here, env = os.path.normpath(r["here"]), r["env"]
    base = here
    if jar is not None:
        jar = os.path.normpath(os.path.join(here, jar))
        if not os.path.isfile(jar):
            return None  # not on disk when the hook reads it, as a rig the same command makes
        base = os.path.dirname(jar)
    if not server:
        if jar is not None and not os.path.isfile(os.path.join(here, os.path.basename(jar))):
            return None  # the server JVM finds no jar of that name in this folder: no server starts
        launched = context_name(base)
        read, text = runtime_properties(launched, here, env, user_home(options, env))
        if own(read):
            return props_refusal(here, launched, read)
        props = java_properties(text) if text is not None else None
        if props is None:
            return None  # it opens none, or loads none: it starts nothing (Bootstrap.java:102 throws, and is caught)
        options, base = vm_tokens(props.get("vm_arguments")), here
    name = context_name(base)
    path, _ = runtime_properties(name, here, env, user_home(options, env))
    if own(path):
        return props_refusal(here, name, path)
    if own_data_dir(options, r):
        return None
    if server:
        return (f"Refused: this starts the standalone's server class, {CONTROLLER}, with no -D{DATA_DIR} among its JVM "
                f"options, {LOST}. Add -D{DATA_DIR}=<its own data directory>/ before the class name ({here}/appdata/ "
                f"for a standalone's default). If this is the user's own server, ask them before starting it.")
    where = (f"whose {launched}-runtime.properties" if read == os.path.join(here, f"{launched}-runtime.properties")
             else f"whose runtime properties file, {tilde(read)},")
    return (f"Refused: this starts the standalone in {here}, {where} gives the server JVM no {DATA_DIR} in "
            f"vm_arguments, {LOST}. Append -D{DATA_DIR}=<its own data directory>/ ({here}/appdata/ for a standalone's "
            f"default) to vm_arguments there, in a command of its own: the launcher passes the server JVM only "
            f"vm_arguments, so a -D on this command does not reach it. If this is the user's own server, ask them "
            f"before starting it.")


def props_refusal(here, name, path):
    return (f"Refused: this starts the standalone in {here}, which holds no {name}-runtime.properties the standalone "
            f"can open, so it reads {tilde(path)} instead, the user's own: the server would start on that file's "
            f"settings, its database and ports among them, and may write its ports back to it. Write "
            f"{here}/{name}-runtime.properties first, in a command of its own, with the rig's own settings and a "
            f"vm_arguments holding -D{DATA_DIR}=<its own data directory>/ ({here}/appdata/ for a standalone's "
            f"default). If this is the user's own server, ask them before starting it.")


def server_refusal(runs):
    for start in standalone_starts(runs):
        reason = standalone_refusal(*start)
        if reason:
            return reason
    for r, pom, goals in maven_runs(runs):
        started = [g for g in goals if SERVER.search(g)]
        if not started or printed(goals):
            continue
        text, project = pom_of(r["here"], pom)
        if text is None or "openmrs" not in text.lower() or named(DATA_DIR, r) or named(HOME, r):
            continue
        return (f"Refused: `{shown(started)}` starts an OpenMRS server in {project} with no data directory named, "
                f"{LOST}. Add -D{DATA_DIR}=<scratch>/ -Dlog4j2.configurationFile=<scratch>/log4j2.xml, or start a "
                f"core WAR with `~/.claude/bin/omrs-rig start DIR --war WAR --port PORT --db-url URL --db-user USER`. "
                f"To use the user's own data on purpose, name it: -D{DATA_DIR}=$HOME/.OpenMRS/.")
    return None


def install_refusal(runs):
    for r, pom, goals in maven_runs(runs):
        installs = [g for g in goals if INSTALL.search(g)]
        if installs and skips_install(r):
            installs = [g for g in installs if not SKIPPED.search(g)]
        if not installs or printed(goals) or named(REPO, r) or named(HOME, r) or settings_repository(r):
            continue
        return (f"Refused: `{shown(installs)}` in a pr-review session writes to the shared ~/.m2/repository, "
                f"where a SNAPSHOT it installs shadows the published one for every later build. Build with a scratch "
                f"repository, as pr-review's build bullet says: `~/.claude/bin/scratch-m2 DEST` makes one, then build "
                f"with -Dmaven.repo.local=DEST -Dmaven.repo.local.tail=. To install into the shared repository on "
                f"purpose, name it: -Dmaven.repo.local=$HOME/.m2/repository.")
    return None


def build_refusal(runs):
    for r, pom, goals in maven_runs(runs):
        built = [g for g in goals if BUILD.search(g)]
        if not built or printed(goals):
            continue
        text, project = pom_of(r["here"], pom)
        if text is None or "openmrs" not in text.lower() or reaches_tests(DATA_DIR, r) or reaches_tests(HOME, r):
            continue
        return (f"Refused: `{shown(built)}` builds or tests {project}, an OpenMRS project, with no data directory "
                f"named where its test JVM gets it: a test of it that starts OpenMRS {ROLLS}. pr-review's build "
                f"bullet asks for the flag on every mvn, a build that runs no tests included. Add "
                f"-D{DATA_DIR}=<scratch>/ -Dlog4j2.configurationFile=<scratch>/log4j2.xml to the command: a -D there "
                f"reaches a forked test JVM, one in MAVEN_OPTS or .mvn/jvm.config does not. To use the user's own "
                f"data on purpose, name it: -D{DATA_DIR}=$HOME/.OpenMRS/.")
    return None


def refusal(command, cwd, env, transcript, agent=None):
    runs = walk(command, cwd, env)
    reason = (server_refusal(runs) or install_refusal(runs) or build_refusal(runs)) if runs else None
    return reason if reason and a_review(transcript, agent) else None


def main():
    try:
        data = json.load(sys.stdin)
        reason = refusal(data["tool_input"]["command"], data.get("cwd") or os.getcwd(), dict(os.environ),
                         data.get("transcript_path"), data.get("agent_id"))
    except Exception:  # a hook that fails closed stops every Bash call
        return 0
    if reason:
        json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                          "permissionDecisionReason": reason}}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
