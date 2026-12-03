#!/opt/homebrew/opt/bash/bin/bash
# Lock answer-bearing paths, run the 10 wave-2 probes in parallel, restore the locks on any exit.
P=/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/97041762-3f50-4690-b5c8-e7834c409ba3/scratchpad/replay77
PX=http://127.0.0.1:9; NP=api.anthropic.com,.anthropic.com,claude.ai,.claude.ai,localhost,127.0.0.1
export GH_TOKEN=invalid-for-replay GITHUB_TOKEN=invalid-for-replay HTTPS_PROXY=$PX HTTP_PROXY=$PX ALL_PROXY=$PX https_proxy=$PX http_proxy=$PX all_proxy=$PX NO_PROXY=$NP no_proxy=$NP
export JAVA_TOOL_OPTIONS="-Dhttp.proxyHost=127.0.0.1 -Dhttp.proxyPort=9 -Dhttps.proxyHost=127.0.0.1 -Dhttps.proxyPort=9"
export PATH="$P/bin:$PATH" GIT_CONFIG_GLOBAL="$P/gitconfig"
PLAN=$(python3 -I -c "import json; d=json.load(open('$P/runs-plan2.json')); print(' '.join(f'{r}:{k}' for r, k in sorted(d.items())))")
MODES=/Users/danielkayiwa/.claude/blind-runs/rp77-wave2-modes.txt; : > $MODES
while read -r p; do echo "$(stat -f '%Lp' "$p") $p" >> $MODES; done < $P/lock-list2.txt
cp $MODES /Users/danielkayiwa/.claude/blind-runs/rp77-wave2-modes.txt.bak
restore() { while read -r mode path; do chmod "$mode" "$path"; done < $MODES; echo "restored $(wc -l < $MODES | tr -d ' ') paths $(date -u +%H:%M:%S)" > $P/restored2.txt; }
trap restore EXIT
while read -r mode path; do chmod 000 "$path"; done < $MODES
echo "locked $(wc -l < $MODES | tr -d ' ') paths $(date -u +%H:%M:%S)" > $P/locked2.txt
: > $P/exits2.txt
for pair in $PLAN; do run=${pair%%:*}; k=${pair##*:}
  ( s=$(date -u +%H:%M:%S); /Users/danielkayiwa/.claude/bin/blind-run --deadline 1800 --repo $P/frozen77.git --ref pr-77 $run $P/briefs/brief-$k.md > $P/logs2/$run.stdout 2> $P/logs2/$run.stderr; echo "$run exit=$? start=$s end=$(date -u +%H:%M:%S) $(tail -1 $P/logs2/$run.stderr)" >> $P/exits2.txt ) &
  sleep 2
done
wait
echo "wave done $(date -u +%H:%M:%S)" >> $P/exits2.txt
