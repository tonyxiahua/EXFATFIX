#!/bin/zsh
# renew.sh [SIZE] : puts my four test images aside on Rescue and makes fresh ones
M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; T=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211
S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad
cd /; sh $M/mac/images.sh off | grep -v disk3s1
if [ "$(hdiutil info | grep -c "$S/me_mac/img")" != 0 ]; then echo "still attached"; exit 1; fi
n=1; while [ -e $T/scratch_moved/me_mac_$n ]; do n=$(( n + 1 )); done
mkdir -p $T/scratch_moved/me_mac_$n; chgrp -R staff $S/me_mac/img; /usr/bin/python3 -I $M/mac/mvdir.py $S/me_mac/img $T/scratch_moved/me_mac_$n/img && SIZE=${1:-2000m} sh $M/mac/images.sh on 2>&1 | grep " on "
df -h /private/tmp | tail -1 | awk '{print $4}'
