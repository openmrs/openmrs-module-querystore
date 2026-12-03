#!/opt/homebrew/opt/bash/bin/bash
# Lock answer-bearing paths, run wave 6 (E4a, E4b on #77 and #55) in parallel, restore the locks on any exit.
P=/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/97041762-3f50-4690-b5c8-e7834c409ba3/scratchpad/replay77
P55=/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/97041762-3f50-4690-b5c8-e7834c409ba3/scratchpad/replay55
PX=http://127.0.0.1:9; NP=api.anthropic.com,.anthropic.com,claude.ai,.claude.ai,localhost,127.0.0.1
export GH_TOKEN=invalid-for-replay GITHUB_TOKEN=invalid-for-replay HTTPS_PROXY=$PX HTTP_PROXY=$PX ALL_PROXY=$PX https_proxy=$PX http_proxy=$PX all_proxy=$PX NO_PROXY=$NP no_proxy=$NP
export JAVA_TOOL_OPTIONS="-Dhttp.proxyHost=127.0.0.1 -Dhttp.proxyPort=9 -Dhttps.proxyHost=127.0.0.1 -Dhttps.proxyPort=9"
BASEPATH="$PATH"
PLAN=$(python3 -I -c "import json; d=json.load(open('$P/runs-plan6.json')); print(' '.join(f'{r}:{v[\"case\"]}:{v[\"skill\"]}' for r, v in sorted(d.items())))")
MODES=/Users/danielkayiwa/.claude/blind-runs/rp-wave6-modes.txt; : > $MODES
while read -r p; do echo "$(stat -f '%Lp' "$p") $p" >> $MODES; done < $P/lock-list6.txt
cp $MODES /Users/danielkayiwa/.claude/blind-runs/rp-wave6-modes.txt.bak
restore() { while read -r mode path; do chmod "$mode" "$path"; done < $MODES; echo "restored $(wc -l < $MODES | tr -d ' ') paths $(date -u +%H:%M:%S)" > $P/restored6.txt; }
trap restore EXIT
while read -r mode path; do chmod 000 "$path"; done < $MODES
echo "locked $(wc -l < $MODES | tr -d ' ') paths $(date -u +%H:%M:%S)" > $P/locked6.txt
mkdir -p $P/logs6; : > $P/exits6.txt
for item in $PLAN; do
  run=${item%%:*}; rest=${item#*:}; case=${rest%%:*}; k=${rest##*:}
  if [ "$case" = 77 ]; then
    CP=$P; REPO=$P/frozen77.git; REF=pr-77; BRIEF=$P/briefs/brief-$k.md
  else
    CP=$P55; REPO=$P55/frozen55.git; REF=pr-55; BRIEF=$P55/briefs/brief55-$k.md
  fi
  ( s=$(date -u +%H:%M:%S)
    PATH="$CP/bin:$BASEPATH" GIT_CONFIG_GLOBAL="$CP/gitconfig" /Users/danielkayiwa/.claude/bin/blind-run --deadline 1800 --repo $REPO --ref $REF $run $BRIEF > $P/logs6/$run.stdout 2> $P/logs6/$run.stderr
    echo "$run exit=$? start=$s end=$(date -u +%H:%M:%S) $(tail -1 $P/logs6/$run.stderr)" >> $P/exits6.txt ) &
  sleep 3
done
wait
echo "wave done $(date -u +%H:%M:%S)" >> $P/exits6.txt
