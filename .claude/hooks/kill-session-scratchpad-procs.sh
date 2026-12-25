#!/bin/bash
# SessionEnd hook: stop the processes a session left running out of a scratchpad (a throwaway mysqld, mariadbd,
# tomcat or llama-server), when the user left the session (reason prompt_input_exit or logout), cleared it
# (clear), or closed the terminal of an interactive one (reason other, CLAUDE_CODE_ENTRYPOINT cli). A headless
# `claude -p` run (CLAUDE_CODE_ENTRYPOINT sdk-cli) is left alone, whatever its reason: pool-run and blind-run resume
# such a run where it stopped, and it must find its servers. On Claude Code 2.1.358 (2026-12-24) /exit gave
# prompt_input_exit, /clear clear, a closed terminal other with entrypoint cli, and a headless run, fresh or resumed,
# other, with entrypoint sdk-cli where it was read (a fresh one). So /clear stops the servers of the conversation it
# clears, and a session resumed after it ended any of these ways finds its servers gone; any other reason stops
# nothing, and what a switch by /resume gives was not measured, nor whether the hook lives through its wait after a
# closed terminal. A session whose tasks carry over to another (2026-11-05: `/background` does that, as traced in the
# 2.1.318 binary, not run) would lose them on any end this hook acts on, which was not measured: of the 472 interactive
# session transcripts (entrypoint cli) active from 2026-11-05 to 2026-12-24, none typed /background, and 444 typed
# /effort.
#
# A process is the session's when its command line names a scratchpad ("/scratchpad" then "/" or a space) and either
# "/<session_id>/scratchpad", the layout scratchpads had until December, or its environment holds
# CLAUDE_CODE_SESSION_ID=<session_id>, which the Bash tool gives each command it runs. Scratchpads are now
# <tmp>/s/<n>/scratchpad, with no session id in the path. macOS shows the environment of the user's own processes, but
# not of platform binaries such as /usr/bin/tail and /usr/bin/perl, so one of those is the session's when its command
# line names the session's own scratchpad_dir, which an interactive session's SessionEnd input carries (with or without
# /private in front); it is stopped whoever started it. A `claude` process, a blind-run and a pool-run are never stopped
# themselves: they carry the session's id and often a scratchpad in their arguments, and their runs outlive it; a script
# that launches them from a scratchpad is stopped, and its later runs never start, and one piped into a platform binary
# that names the scratchpad, or started under `timeout`, can end with it. Two terminals on one session id share its
# servers. A process whose command line names no scratchpad (relative paths, a rewritten title) is missed. It cannot
# stop a process a session leaves while it is still open, as the mysqld orphaned on 2026-11-01 was. It logs what it
# stops to ~/.claude/logs/kill-session-scratchpad-procs.log (KILL_SESSION_LOG overrides it).

input=$(cat)
sid=$(jq -r '.session_id // empty' <<<"$input")
reason=$(jq -r '.reason // empty' <<<"$input")
dir=$(jq -r '.scratchpad_dir // empty' <<<"$input")
log="${KILL_SESSION_LOG:-$HOME/.claude/logs/kill-session-scratchpad-procs.log}"

# Refuse anything but a uuid-shaped id, and a folder not named scratchpad: an empty or odd one must never widen the
# match.
[[ "$sid" =~ ^[0-9a-fA-F-]{36}$ ]] || exit 0
[[ "$dir" == /?*/scratchpad ]] || dir=
[ "${CLAUDE_CODE_ENTRYPOINT:-}" = sdk-cli ] && exit 0  # a headless run: it is resumed
case "$reason" in
  prompt_input_exit|logout|clear) ;;
  other) [ "${CLAUDE_CODE_ENTRYPOINT:-}" = cli ] || exit 0 ;;  # a closed terminal
  *) exit 0 ;;
esac
agent='^([^ ]*/)?claude |/(blind-run|pool-run) '

mine() {  # the pids of the session's scratchpad processes, one per line; "-p <pid,...>" looks at those alone
  local pid cmd full
  while read -r pid cmd; do
    [[ "$cmd " == */scratchpad[/\ ]* ]] || continue
    [[ "$cmd " =~ $agent ]] && continue
    if [[ "$cmd " == */"$sid"/scratchpad[/\ ]* ]]; then echo "$pid"; continue; fi
    full=$(ps -E -ww -o command= -p "$pid") || continue  # gone since the list was taken
    if [ -n "${full:${#cmd}}" ]; then
      [[ " ${full:${#cmd}} " == *" CLAUDE_CODE_SESSION_ID=$sid "* ]] && echo "$pid"
    elif [ -n "$dir" ] && [[ "$cmd " == *"${dir#/private}"[/\ ]* ]]; then
      echo "$pid"  # its environment hidden: the session's by its folder
    fi
  done < <(ps "${@:--ax}" -ww -o pid=,command=)
}

pids=$(mine)
[ -z "$pids" ] && exit 0

mkdir -p "$(dirname "$log")"
{
  echo "$(date '+%F %T') session $sid ended ($reason); stopping:"
  ps -o pid=,command= -p $(echo $pids | tr ' ' ',') | cut -c1-300
} >> "$log"

kill $pids 2>/dev/null
# Give servers 5s to shut down cleanly, then force.
for _ in 1 2 3 4 5 6 7 8 9 10; do
  left=$(comm -12 <(echo "$pids" | sort) <(mine -p "$(echo $pids | tr ' ' ,)" | sort))  # still the session's: a pid
  # reused is not
  [ -z "$left" ] && exit 0
  perl -e 'select(undef,undef,undef,0.5)'
done
kill -9 $left 2>/dev/null
echo "$(date '+%F %T') force-killed: $(echo $left)" >> "$log"
exit 0
