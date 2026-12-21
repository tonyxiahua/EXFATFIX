#!/bin/zsh
# lives.sh BINARY OUTDIR BASE SCRIPT FROM PER_PROCESS PROCESSES TAG [more args]
# random lives of the second reviewer (reader/r20 r24 r25 r28 r34) with another binary; BASE: folder for the cases that run with "hfs"
# output OUTDIR/TAG_k.txt, then a summary
cd /; B=${0:A:h}/reader; EXE=$1; OUT=$2; BASE=$3; SCRIPT=$4; FROM=$5; PER=$6; N=$7; TAG=$8; shift 8
mkdir -p $OUT $BASE/new; [[ -e $BASE/lib ]] || ln -s $B/base/lib $BASE/lib
for k in $(seq 0 $(($N - 1))); do
  CASE_BASE=$BASE EXE_UNDER_TEST=$EXE nice -n 5 /usr/bin/python3 -I $B/$SCRIPT.py $(($FROM + $k * $PER)) $(($FROM + ($k + 1) * $PER)) $@ > $OUT/${TAG}_$k.txt 2>&1 &
done
wait
cat $OUT/${TAG}_*.txt | grep -c '^seed ' | read n; cat $OUT/${TAG}_*.txt | grep -c '<<<<<<\|TROUBLE\|script error' | read t
echo "$TAG: $n lives, $t with trouble" | tee -a $OUT/summary.txt
grep -h '<<<<<<\|TROUBLE\|script error\|Traceback\|Error' $OUT/${TAG}_*.txt | head -20
