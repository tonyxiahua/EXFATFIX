#!/bin/zsh
# takes what finished cases left on my two test disks in memory over to Rescue
cd /; M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; D=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/scratch_moved/night_1212
for x in me_ram2 me_ram; do
  mv $S/$x/cb $S/$x/cb_0419 && mkdir $S/$x/cb
  chflags -R nouchg $S/$x/cb_0419; chmod -R u+rwX $S/$x/cb_0419
  /usr/bin/python3 -I $M/mac/mvdir.py $S/$x/cb_0419 $D/${x}_cb_0419 > $D/${x}_cb_0419.log 2>&1
  echo "$x $(date +%H:%M:%S) $(df -m $S/$x | tail -1 | awk '{print $4}') MB free"
done
echo "RAM EMPTY 2 DONE"
