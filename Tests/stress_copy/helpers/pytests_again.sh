#!/bin/zsh
# the cases that failed, once more, one after the other
S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; OUT=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/pytests/ram_z9a; cd /
until grep -q "PYTESTS DONE" $OUT/summary.txt; do sleep 2; done
mkdir -p $S/alt5_0
for c in $(grep "rc=[^0]" $OUT/summary.txt | cut -d' ' -f1); do
  ALT_DIR=$S/alt5_0 /usr/bin/python3 -I -B $M/pytests/test11_z.py $M/pyz9a/rescue_copy.py $M/pyz9a/verify_copy.py $S/me_ram/pt/again_$c $c > $OUT/again_$c.txt 2>&1 < /dev/null
  echo "again $c rc=$? $(tail -1 $OUT/again_$c.txt | cut -c1-120)" >> $OUT/again.txt
  /usr/bin/python3 -I $S/empty_files.py $S/me_ram/pt/again_$c > /dev/null 2>&1
done
echo "AGAIN DONE $(date +%T)" >> $OUT/again.txt
