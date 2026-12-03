#!/opt/homebrew/opt/bash/bin/bash
# Wave 10: E4c on #77, #55, #6462 (Step 1-2), three full #77 rounds, and two networked refuters. Locks restored on exit.
P=/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/97041762-3f50-4690-b5c8-e7834c409ba3/scratchpad/replay77
P55=/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/97041762-3f50-4690-b5c8-e7834c409ba3/scratchpad/replay55
P6=/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/97041762-3f50-4690-b5c8-e7834c409ba3/scratchpad/replay6462
BR=/Users/danielkayiwa/.claude/bin/blind-run
PX=http://127.0.0.1:9; NP=api.anthropic.com,.anthropic.com,claude.ai,.claude.ai,localhost,127.0.0.1
PLAN=$(python3 -I -c "import json; d=json.load(open('$P/runs-plan10b.json')); print(' '.join(f'{r}:{v[\"case\"]}' for r, v in sorted(d.items())))")
MODES=/Users/danielkayiwa/.claude/blind-runs/rp-wave10b-modes.txt; : > $MODES
while read -r p; do echo "$(stat -f '%Lp' "$p") $p" >> $MODES; done < $P/lock-list10b.txt
cp $MODES $MODES.bak
restore() { while read -r mode path; do chmod "$mode" "$path"; done < $MODES; echo "restored $(wc -l < $MODES | tr -d ' ') paths $(date -u +%H:%M:%S)" > $P/restored10b.txt; }
trap restore EXIT
while read -r mode path; do chmod 000 "$path"; done < $MODES
echo "locked $(wc -l < $MODES | tr -d ' ') paths $(date -u +%H:%M:%S)" > $P/locked10b.txt
mkdir -p $P/logs10b; : > $P/exits10b.txt
frozen() { # case-dir repo ref brief deadline run
  env GH_TOKEN=invalid-for-replay GITHUB_TOKEN=invalid-for-replay HTTPS_PROXY=$PX HTTP_PROXY=$PX ALL_PROXY=$PX https_proxy=$PX http_proxy=$PX all_proxy=$PX NO_PROXY=$NP no_proxy=$NP \
    JAVA_TOOL_OPTIONS="-Dhttp.proxyHost=127.0.0.1 -Dhttp.proxyPort=9 -Dhttps.proxyHost=127.0.0.1 -Dhttps.proxyPort=9" \
    PATH="$1/bin:$PATH" GIT_CONFIG_GLOBAL="$1/gitconfig" $BR --deadline $5 --repo $2 --ref $3 $6 $4
}
for item in $PLAN; do run=${item%%:*}; case=${item##*:}
  ( s=$(date -u +%H:%M:%S)
    case $case in
      77) frozen $P $P/frozen77.git pr-77 $P/briefs/brief-k12.md 1800 $run ;;
      77full) frozen $P $P/frozen77.git pr-77 $P/briefs/brief-full-k12.md 3000 $run ;;
      55) frozen $P55 $P55/frozen55.git pr-55 $P55/briefs/brief55-k12.md 1800 $run ;;
      6462) frozen $P6 $P6/frozen6462.git pr-6462 $P6/briefs/brief6462-k12.md 2400 $run ;;
      refute) n=$(( ${run##*refute} - 2 )); $BR --deadline 2400 $run $P/briefs/refute4-$n.md ;;
    esac > $P/logs10b/$run.stdout 2> $P/logs10b/$run.stderr
    echo "$run exit=$? start=$s end=$(date -u +%H:%M:%S) $(tail -1 $P/logs10b/$run.stderr)" >> $P/exits10b.txt ) &
  sleep 3
done
wait
echo "wave done $(date -u +%H:%M:%S)" >> $P/exits10b.txt
