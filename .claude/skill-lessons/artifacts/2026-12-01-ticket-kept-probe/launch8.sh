#!/opt/homebrew/opt/bash/bin/bash
# Wave 8: #6462 replay (B vs E4a) in its frozen environment, and two networked refuters of E4a. Locks restored on exit.
P=/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/97041762-3f50-4690-b5c8-e7834c409ba3/scratchpad/replay77
P6=/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/97041762-3f50-4690-b5c8-e7834c409ba3/scratchpad/replay6462
BR=/Users/danielkayiwa/.claude/bin/blind-run
PX=http://127.0.0.1:9; NP=api.anthropic.com,.anthropic.com,claude.ai,.claude.ai,localhost,127.0.0.1
PLAN=$(python3 -I -c "import json; d=json.load(open('$P/runs-plan8.json')); print(' '.join(f'{r}:{v[\"skill\"]}' for r, v in sorted(d.items())))")
MODES=/Users/danielkayiwa/.claude/blind-runs/rp-wave8-modes.txt; : > $MODES
while read -r p; do echo "$(stat -f '%Lp' "$p") $p" >> $MODES; done < $P/lock-list8.txt
cp $MODES $MODES.bak
restore() { while read -r mode path; do chmod "$mode" "$path"; done < $MODES; echo "restored $(wc -l < $MODES | tr -d ' ') paths $(date -u +%H:%M:%S)" > $P/restored8.txt; }
trap restore EXIT
while read -r mode path; do chmod 000 "$path"; done < $MODES
echo "locked $(wc -l < $MODES | tr -d ' ') paths $(date -u +%H:%M:%S)" > $P/locked8.txt
mkdir -p $P/logs8; : > $P/exits8.txt
for item in $PLAN; do run=${item%%:*}; k=${item##*:}
  ( s=$(date -u +%H:%M:%S)
    env GH_TOKEN=invalid-for-replay GITHUB_TOKEN=invalid-for-replay HTTPS_PROXY=$PX HTTP_PROXY=$PX ALL_PROXY=$PX https_proxy=$PX http_proxy=$PX all_proxy=$PX NO_PROXY=$NP no_proxy=$NP \
      JAVA_TOOL_OPTIONS="-Dhttp.proxyHost=127.0.0.1 -Dhttp.proxyPort=9 -Dhttps.proxyHost=127.0.0.1 -Dhttps.proxyPort=9" \
      PATH="$P6/bin:$PATH" GIT_CONFIG_GLOBAL="$P6/gitconfig" \
      $BR --deadline 2400 --repo $P6/frozen6462.git --ref pr-6462 $run $P6/briefs/brief6462-$k.md > $P/logs8/$run.stdout 2> $P/logs8/$run.stderr
    echo "$run exit=$? start=$s end=$(date -u +%H:%M:%S) $(tail -1 $P/logs8/$run.stderr)" >> $P/exits8.txt ) &
  sleep 3
done
for n in 1 2; do run=e4a-refute$n
  ( s=$(date -u +%H:%M:%S)
    $BR --deadline 2400 $run $P/briefs/refute2-$n.md > $P/logs8/$run.stdout 2> $P/logs8/$run.stderr
    echo "$run exit=$? start=$s end=$(date -u +%H:%M:%S) $(tail -1 $P/logs8/$run.stderr)" >> $P/exits8.txt ) &
  sleep 3
done
wait
echo "wave done $(date -u +%H:%M:%S)" >> $P/exits8.txt
