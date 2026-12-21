#!/bin/zsh
cd /
for d in mg_14b_APFS mg_14b_HFS+ r17d_HFS+; do chgrp -R staff /private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/me_outage/$d; /usr/bin/python3 -I /Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/mac/mvdir.py /private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/me_outage/$d /Volumes/Rescue/_rescue_work/logs/copier_fix_1211/scratch_moved/me_outage/$d; done
chgrp -R staff /private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/me_pow/tests; /usr/bin/python3 -I /Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/mac/mvdir.py /private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/me_pow/tests /Volumes/Rescue/_rescue_work/logs/copier_fix_1211/scratch_moved/me_pow_tests_0548
echo "MOVED 0633 $(date +%T)"
