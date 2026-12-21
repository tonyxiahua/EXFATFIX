#!/bin/zsh
# moves finished test folders from the internal disk to Rescue
S=${EXFAT_TEST_SCRATCH:?}; T=${EXFAT_STRESS_OLD:?}; M=$T/fix2/mine; D=$T/scratch_moved/night_1212
cd /
for n in me_pow_0642 me_outage_0642; do
  chflags -R nouchg $S/$n 2>/dev/null; chmod -R u+rwX $S/$n 2>/dev/null; chgrp -R staff $S/$n 2>/dev/null
  /usr/bin/python3 -I $M/mac/mvdir.py $S/$n $D/$n >> $D/progress_$n.txt 2>&1
  echo "$n $(date +%T) $(df -m / | tail -1 | awk '{print $4}') MB free" >> $D/progress.txt
done
echo MOVED 0642 >> $D/progress.txt
