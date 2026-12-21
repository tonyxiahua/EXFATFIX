#!/bin/zsh
# moves my own old test folders from the internal disk to Rescue (checked copy, then away here); files with holes stay for pack_sparse.py
cd /; M=${EXFAT_STRESS_HOME:?}; S=${EXFAT_TEST_SCRATCH:?}; D=${EXFAT_STRESS_OLD:?}/scratch_moved/night_1212
for n in me_rv2_old crash ed_18_tests p35_try_old1 p35_try_old2 p35_try_old3 p35_try_old4; do
  [[ -d $S/$n ]] || continue
  chflags -R nouchg $S/$n; chmod -R u+rwX $S/$n; chgrp -R staff $S/$n
  /usr/bin/python3 -I $M/mac/mvdir.py $S/$n $D/${n//\//_} > $D/${n//\//_}.log 2>&1
  echo "$n $(date +%H:%M:%S) $(df -m / | tail -1 | awk '{print $4}') MB free" >> $D/progress.txt
done
echo MOVED >> $D/progress.txt
