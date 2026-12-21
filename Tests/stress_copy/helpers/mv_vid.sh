#!/bin/zsh
cd /
chflags -R nouchg ${EXFAT_TEST_SCRATCH:?}/vid_old; chmod -R u+rwX ${EXFAT_TEST_SCRATCH:?}/vid_old; chgrp -R staff ${EXFAT_TEST_SCRATCH:?}/vid_old
/usr/bin/python3 -I ${EXFAT_STRESS_HOME:?}/mac/mvdir.py ${EXFAT_TEST_SCRATCH:?}/vid_old ${EXFAT_STRESS_OLD:?}/scratch_moved/night_1212/vid_old > ${EXFAT_STRESS_OLD:?}/scratch_moved/night_1212/vid_old.log 2>&1
echo "vid_old moved $(date +%H:%M:%S)" >> ${EXFAT_STRESS_OLD:?}/scratch_moved/night_1212/progress.txt
mkdir -p ${EXFAT_TEST_SCRATCH:?}/st13_old; for n in all disk_f disk_neg; do [[ -d ${EXFAT_TEST_SCRATCH:?}/st13/$n ]] && mv ${EXFAT_TEST_SCRATCH:?}/st13/$n ${EXFAT_TEST_SCRATCH:?}/st13_old/; done; [[ -d ${EXFAT_TEST_SCRATCH:?}/st14/all ]] && mv ${EXFAT_TEST_SCRATCH:?}/st14/all ${EXFAT_TEST_SCRATCH:?}/st13_old/all_14a
chflags -R nouchg ${EXFAT_TEST_SCRATCH:?}/st13_old; chmod -R u+rwX ${EXFAT_TEST_SCRATCH:?}/st13_old
/usr/bin/python3 -I ${EXFAT_STRESS_HOME:?}/mac/pack_sparse.py pack ${EXFAT_TEST_SCRATCH:?}/st13_old ${EXFAT_STRESS_OLD:?}/scratch_moved/night_1212/st13_old.pack > ${EXFAT_STRESS_OLD:?}/scratch_moved/night_1212/st13_old_pack.log 2>&1
echo "st13_old packed $(date +%H:%M:%S)" >> ${EXFAT_STRESS_OLD:?}/scratch_moved/night_1212/progress.txt
