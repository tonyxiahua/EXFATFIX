#!/bin/zsh
# pytests_ram.sh TOOLS OUTDIR LANES : every case of the Python test file by itself, on the memory disk; the folder is emptied after each case
S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; TOOLS=$1; OUT=$2; N=$3; cd /; mkdir -p $OUT $S/me_ram/pt12v
L=(${(f)"$(cat $M/pytests/cases12v.txt)"})
for k in $(seq 0 $((N - 1))); do
  ( mkdir -p $S/alt8_$k
    i=0
    for c in $L; do
      (( i++ % N == k )) || continue
      ALT_DIR=$S/alt8_$k /usr/bin/python3 -I -B $M/pytests/test12v.py $TOOLS/rescue_copy.py $TOOLS/verify_copy.py $S/me_ram/pt12v/$c $c > $OUT/$c.txt 2>&1 < /dev/null
      echo "$c rc=$? $(tail -1 $OUT/$c.txt | cut -c1-120)" >> $OUT/summary.txt
      /usr/bin/python3 -I $S/empty_files.py $S/me_ram/pt12v/$c > /dev/null 2>&1
    done ) &
done
wait
echo "PYTESTS DONE $(date +%T)" >> $OUT/summary.txt
