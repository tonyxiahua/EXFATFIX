#!/bin/zsh
# takes what old cases left on my test disk in memory over to Rescue, then repeats the cases that had no room
cd /; M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; D=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/scratch_moved/night_1212
mkdir -p $D
mv $S/me_ram/cb $S/me_ram/cb_old && mkdir $S/me_ram/cb
chflags -R nouchg $S/me_ram/cb_old $S/me_ram/w; chmod -R u+rwX $S/me_ram/cb_old $S/me_ram/w
/usr/bin/python3 -I $M/mac/mvdir.py $S/me_ram/cb_old $D/me_ram_cb > $D/me_ram_cb.log 2>&1
/usr/bin/python3 -I $M/mac/mvdir.py $S/me_ram/w $D/me_ram_w > $D/me_ram_w.log 2>&1
mkdir -p $S/me_ram/w
df -m $S/me_ram | tail -1
mkdir -p $M/t_cases/out/r10b
LIMIT=900 TDIR=$S/me_ram/tests CASE_BASE=$S/me_ram/cb zsh $M/run_cases.sh $M/bin/mg_13d $M/t_cases/out/r10b 2 $M/t_cases/new/{n28_partial,n29_worse_in_pass2,n45c_failed_then_cut,n49_last_ones,n21_patience}.py
echo "RAM CASES DONE"
