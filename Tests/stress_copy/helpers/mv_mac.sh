#!/bin/zsh
S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; T=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211; M=$T/fix2/mine; D=$T/scratch_moved
cd /; chgrp -R staff $S/me_mac/img
/usr/bin/python3 -I $M/mac/mvdir.py $S/me_mac/img $D/me_mac_final/img >> $D/night_1212/progress_me_mac.txt 2>&1
echo "me_mac images moved $(date +%T) $(df -m / | tail -1 | awk '{print $4}') MB free" >> $D/night_1212/progress.txt
