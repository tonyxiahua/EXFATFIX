#!/bin/zsh
# takes what finished cases left on my two test disks in memory over to Rescue
cd /; M=${EXFAT_STRESS_HOME:?}; S=${EXFAT_TEST_SCRATCH:?}; D=${EXFAT_STRESS_OLD:?}/scratch_moved/night_1212
for x in me_ram2 me_ram; do
  mv $S/$x/cb $S/$x/cb_0419 && mkdir $S/$x/cb
  chflags -R nouchg $S/$x/cb_0419; chmod -R u+rwX $S/$x/cb_0419
  /usr/bin/python3 -I $M/mac/mvdir.py $S/$x/cb_0419 $D/${x}_cb_0419 > $D/${x}_cb_0419.log 2>&1
  echo "$x $(date +%H:%M:%S) $(df -m $S/$x | tail -1 | awk '{print $4}') MB free"
done
echo "RAM EMPTY 2 DONE"
