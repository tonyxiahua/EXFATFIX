#!/bin/zsh
# moves finished test results from the disks in memory and the internal disk to Rescue
M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; T=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/scratch_moved
for x in "$S/me_ram/cb me_ram_1212b_cb" "$S/me_ram/w/sweep me_ram_1212b_sweep" "$S/me_ram2/cb me_ram2_1212b_cb" "$S/me_rv2 me_rv2_1212b"; do
  a=${x% *}; b=$T/${x##* }
  chflags -R nouchg,noschg $a 2>/dev/null; chmod -R u+rwX $a 2>/dev/null; chgrp -R staff $a 2>/dev/null
  /usr/bin/python3 -I $M/mac/mvdir.py $a $b > $T/${x##* }.log 2>&1; echo "$(date +%H:%M:%S) $b rc=$? left: $(find $a 2>/dev/null | wc -l)"
done
