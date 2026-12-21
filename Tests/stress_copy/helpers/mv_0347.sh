#!/bin/zsh
# moves my own old test folders from the internal disk to Rescue (checked copy, then away here)
cd /; M=${EXFAT_STRESS_HOME:?}; S=${EXFAT_TEST_SCRATCH:?}; D=${EXFAT_STRESS_OLD:?}/scratch_moved/night_1212
mkdir -p $D
for n in st12c st12n st13/a st13/b st13/n st13/n2 me_outage st11 me_rv2_old; do
  [[ -d $S/$n ]] || continue
  chflags -R nouchg $S/$n; chmod -R u+rwX $S/$n; chgrp -R staff $S/$n
  /usr/bin/python3 -I $M/mac/mvdir.py $S/$n $D/${n//\//_} > $D/${n//\//_}.log 2>&1
  echo "$n $(date +%H:%M:%S) $(df -m / | tail -1 | awk '{print $4}') MB free" >> $D/progress.txt
done
echo MOVED >> $D/progress.txt
