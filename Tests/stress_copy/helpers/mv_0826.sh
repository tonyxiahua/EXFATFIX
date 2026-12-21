#!/bin/zsh
# my finished test folders from the internal disk to Rescue
S=${EXFAT_TEST_SCRATCH:?}; T=${EXFAT_STRESS_OLD:?}; M=${EXFAT_STRESS_HOME:?}; D=$T/scratch_moved/morning_1212
cd /; mkdir -p $D
for n in me_rv2_0755 me_rv2 me_outage; do
  chflags -R nouchg $S/$n 2>/dev/null; chmod -R u+rwX $S/$n 2>/dev/null; chgrp -R staff $S/$n 2>/dev/null
  /usr/bin/python3 -I $M/mac/mvdir.py $S/$n $D/$n >> $D/progress_$n.txt 2>&1
  echo "$n $(date +%T) $(df -m / | tail -1 | awk '{print $4}') MB free" >> $D/progress.txt
done
for n in me_rv me_ck disk disk_check me_mac macos_audit; do
  chflags -R nouchg $S/$n 2>/dev/null; chmod -R u+rwX $S/$n 2>/dev/null
  /usr/bin/python3 -I $M/mac/pack_sparse.py pack $S/$n $D/$n.pack >> $D/progress_$n.txt 2>&1
  echo "$n packed $(date +%T) $(df -m / | tail -1 | awk '{print $4}') MB free" >> $D/progress.txt
done
echo MOVED 0826 >> $D/progress.txt
