#!/opt/homebrew/opt/bash/bin/bash
# Wave 7: three full #77 rounds under E4b in the frozen environment, and two networked refuters of E4b. Locks restored on exit.
P=/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-chartsearchai/97041762-3f50-4690-b5c8-e7834c409ba3/scratchpad/replay77
BR=/Users/danielkayiwa/.claude/bin/blind-run
PX=http://127.0.0.1:9; NP=api.anthropic.com,.anthropic.com,claude.ai,.claude.ai,localhost,127.0.0.1
MODES=/Users/danielkayiwa/.claude/blind-runs/rp-wave7-modes.txt; : > $MODES
while read -r p; do echo "$(stat -f '%Lp' "$p") $p" >> $MODES; done < $P/lock-list7.txt
cp $MODES $MODES.bak
restore() { while read -r mode path; do chmod "$mode" "$path"; done < $MODES; echo "restored $(wc -l < $MODES | tr -d ' ') paths $(date -u +%H:%M:%S)" > $P/restored7.txt; }
trap restore EXIT
while read -r mode path; do chmod 000 "$path"; done < $MODES
echo "locked $(wc -l < $MODES | tr -d ' ') paths $(date -u +%H:%M:%S)" > $P/locked7.txt
mkdir -p $P/logs7; : > $P/exits7.txt
for n in 1 2 3; do run=rp77-full-$n
  ( s=$(date -u +%H:%M:%S)
    env GH_TOKEN=invalid-for-replay GITHUB_TOKEN=invalid-for-replay HTTPS_PROXY=$PX HTTP_PROXY=$PX ALL_PROXY=$PX https_proxy=$PX http_proxy=$PX all_proxy=$PX NO_PROXY=$NP no_proxy=$NP \
      JAVA_TOOL_OPTIONS="-Dhttp.proxyHost=127.0.0.1 -Dhttp.proxyPort=9 -Dhttps.proxyHost=127.0.0.1 -Dhttps.proxyPort=9" \
      PATH="$P/bin:$PATH" GIT_CONFIG_GLOBAL="$P/gitconfig" \
      $BR --deadline 3000 --repo $P/frozen77.git --ref pr-77 $run $P/briefs/brief-full-k10.md > $P/logs7/$run.stdout 2> $P/logs7/$run.stderr
    echo "$run exit=$? start=$s end=$(date -u +%H:%M:%S) $(tail -1 $P/logs7/$run.stderr)" >> $P/exits7.txt ) &
  sleep 3
done
for n in 1 2; do run=e4b-refute$n
  ( s=$(date -u +%H:%M:%S)
    $BR --deadline 2400 $run $P/briefs/refute-$n.md > $P/logs7/$run.stdout 2> $P/logs7/$run.stderr
    echo "$run exit=$? start=$s end=$(date -u +%H:%M:%S) $(tail -1 $P/logs7/$run.stderr)" >> $P/exits7.txt ) &
  sleep 3
done
wait
echo "wave done $(date -u +%H:%M:%S)" >> $P/exits7.txt
