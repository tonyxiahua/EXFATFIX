#!/bin/zsh
S=${EXFAT_TEST_SCRATCH:?}; T=${EXFAT_STRESS_OLD:?}; M=$T/fix2/mine; D=$T/scratch_moved
cd /; chgrp -R staff $S/me_mac/img
/usr/bin/python3 -I $M/mac/mvdir.py $S/me_mac/img $D/me_mac_final/img >> $D/night_1212/progress_me_mac.txt 2>&1
echo "me_mac images moved $(date +%T) $(df -m / | tail -1 | awk '{print $4}') MB free" >> $D/night_1212/progress.txt
