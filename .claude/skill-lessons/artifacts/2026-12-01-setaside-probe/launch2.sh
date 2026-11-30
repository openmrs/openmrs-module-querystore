#!/opt/homebrew/opt/bash/bin/bash
# Lock answer-bearing paths, run the 20 probes in parallel, restore the locks on any exit, copy each report out.
P=/private/tmp/claude-501/-Users-danielkayiwa-Projects-openmrs-querystore/98a18390-242c-418c-bdf2-2e9994b3900f/scratchpad/probe
PX=http://127.0.0.1:9; NP=api.anthropic.com,.anthropic.com,claude.ai,.claude.ai,localhost,127.0.0.1
export GH_TOKEN=invalid-for-replay GITHUB_TOKEN=invalid-for-replay HTTPS_PROXY=$PX HTTP_PROXY=$PX ALL_PROXY=$PX https_proxy=$PX http_proxy=$PX all_proxy=$PX NO_PROXY=$NP no_proxy=$NP
export JAVA_TOOL_OPTIONS="-Dhttp.proxyHost=127.0.0.1 -Dhttp.proxyPort=9 -Dhttps.proxyHost=127.0.0.1 -Dhttps.proxyPort=9"
DATE=$(date +%Y-%m-%d)
MODES=$P/modes2.txt; : > $MODES
while read -r p; do echo "$(stat -f '%Lp' "$p") $p" >> $MODES; done < $P/lock-list-2.txt
cp $MODES $P/modes2-backup.txt
restore() { while read -r mode path; do chmod "$mode" "$path"; done < $MODES; echo "restored $(wc -l < $MODES | tr -d ' ') paths $(date -u +%H:%M:%S)" > $P/restored2.txt; }
trap restore EXIT
PLAN=$(python3 -I -c "import json; k=json.load(open('$P/runs-case-2.json')); print(' '.join(f'{r}:{v[\"case\"]}-{v[\"skill\"]}' for r, v in sorted(k.items())))")
while read -r mode path; do chmod 000 "$path"; done < $MODES
echo "locked $(wc -l < $MODES | tr -d ' ') paths $(date -u +%H:%M:%S)" > $P/locked2.txt
: > $P/exits2.txt
for pair in $PLAN; do run=${pair%%:*}; b=${pair##*:}; case=${b%%-*}
  ( s=$(date -u +%H:%M:%S); /Users/danielkayiwa/.claude/bin/blind-run --deadline 1500 --repo $P/frozen$case.git --ref pr-$case $run $P/briefs/brief-$b.md > $P/logs2-$run.stdout 2> $P/logs2-$run.stderr; echo "$run exit=$? start=$s end=$(date -u +%H:%M:%S) $(tail -1 $P/logs2-$run.stderr)" >> $P/exits2.txt; cp ~/.claude/blind-runs/$DATE-$run/log/report.md $P/out2/$run-report.md 2>> $P/copy-errors2.txt ) &
  sleep 2
done
wait
echo "wave done $(date -u +%H:%M:%S)" >> $P/exits2.txt
