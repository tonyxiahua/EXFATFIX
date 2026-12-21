#!/bin/zsh
# sweeps.sh BINARY OUTDIR : all sweeps one after the other, worlds on the disk in memory
export EXE_UNDER_TEST=$1; O=$2
export CASE_BASE=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/me_ram/w
B=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/t_cases/sweep
mkdir -p $O $CASE_BASE/sweep $CASE_BASE/new; cd /
shift 2
for j in "$@"; do
  a=(${=j}); n=${a[1]}; o=$O/${j// /_}.out
  echo "$(date +%T) $j"; /usr/bin/python3 -I $B/$n.py ${a[2,-1]} > $o 2>&1
  cp -n $CASE_BASE/sweep/*.jsonl $O/ 2>/dev/null
  grep "===" $o | cut -c1-200
  df -h $CASE_BASE | tail -1 | awk '{print "   disk in memory: " $5 " used"}'
done
echo done
