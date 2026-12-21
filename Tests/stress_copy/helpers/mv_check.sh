#!/bin/zsh
# finished helpers' folders from the internal disk to Rescue, after my own move has ended
S=${EXFAT_TEST_SCRATCH:?}; T=${EXFAT_STRESS_OLD:?}; M=${EXFAT_STRESS_HOME:?}; D=$T/scratch_moved/night_1212
cd /
until grep -q "MOVED 0748" $D/progress.txt; do sleep 5; done
for n in cases_check cases; do
  chflags -R nouchg $S/$n 2>/dev/null; chmod -R u+rwX $S/$n 2>/dev/null; chgrp -R staff $S/$n 2>/dev/null
  /usr/bin/python3 -I $M/mac/mvdir.py $S/$n $D/$n >> $D/progress_$n.txt 2>&1
  echo "$n $(date +%T) $(df -m / | tail -1 | awk '{print $4}') MB free" >> $D/progress.txt
done
for n in macos_check macos timg; do
  chflags -R nouchg $S/$n 2>/dev/null; chmod -R u+rwX $S/$n 2>/dev/null
  /usr/bin/python3 -I $M/mac/pack_sparse.py pack $S/$n $D/$n.pack >> $D/progress_$n.txt 2>&1
  echo "$n packed $(date +%T) $(df -m / | tail -1 | awk '{print $4}') MB free" >> $D/progress.txt
done
echo MOVED CHECK >> $D/progress.txt
