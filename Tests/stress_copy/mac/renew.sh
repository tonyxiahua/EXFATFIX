#!/bin/zsh
# renew.sh [SIZE] : puts my four test images aside on Rescue and makes fresh ones
M=${EXFAT_STRESS_HOME:?}; T=${EXFAT_STRESS_OLD:?}
S=${EXFAT_TEST_SCRATCH:?}
cd /; sh $M/mac/images.sh off | grep -v disk3s1
if [ "$(hdiutil info | grep -c "$S/me_mac/img")" != 0 ]; then echo "still attached"; exit 1; fi
n=1; while [ -e $T/scratch_moved/me_mac_$n ]; do n=$(( n + 1 )); done
mkdir -p $T/scratch_moved/me_mac_$n; chgrp -R staff $S/me_mac/img; /usr/bin/python3 -I $M/mac/mvdir.py $S/me_mac/img $T/scratch_moved/me_mac_$n/img && SIZE=${1:-2000m} sh $M/mac/images.sh on 2>&1 | grep " on "
df -h /private/tmp | tail -1 | awk '{print $4}'
