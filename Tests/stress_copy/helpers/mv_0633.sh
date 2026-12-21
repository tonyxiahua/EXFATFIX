#!/bin/zsh
cd /
for d in mg_14b_APFS mg_14b_HFS+ r17d_HFS+; do chgrp -R staff ${EXFAT_TEST_SCRATCH:?}/me_outage/$d; /usr/bin/python3 -I ${EXFAT_STRESS_HOME:?}/mac/mvdir.py ${EXFAT_TEST_SCRATCH:?}/me_outage/$d ${EXFAT_STRESS_OLD:?}/scratch_moved/me_outage/$d; done
chgrp -R staff ${EXFAT_TEST_SCRATCH:?}/me_pow/tests; /usr/bin/python3 -I ${EXFAT_STRESS_HOME:?}/mac/mvdir.py ${EXFAT_TEST_SCRATCH:?}/me_pow/tests ${EXFAT_STRESS_OLD:?}/scratch_moved/me_pow_tests_0548
echo "MOVED 0633 $(date +%T)"
