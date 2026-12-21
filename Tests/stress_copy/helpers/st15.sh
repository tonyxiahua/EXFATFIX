#!/bin/zsh
# st15.sh BINARY OUTDIR : the 48 scripted cases in three parts on the disk in memory, emptied in between; then the newer ones
cd /; B=$1; O=$2; M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad
all=($(ls $M/t_cases/out/r9/*.out | while read f; do echo ${f:t:r}; done))
new=(n53_older_there n56_trash_partly n59_swapped n60_creation n61_tags_refused n62_later_marks n64_companions n65_folder_took_name)
mkdir -p $O
part() { k=$1; shift; mkdir -p $S/me_ram/tests_$k $S/me_ram/cb_$k
  LIMIT=900 TDIR=$S/me_ram/tests_$k CASE_BASE=$S/me_ram/cb_$k zsh $M/run_cases.sh $B $O 6 $(for c in $@; do f=$(find $M/t_cases/new $M/t_cases/old $M/t_cases -maxdepth 1 -name "$c.py" 2>/dev/null | head -1); [[ -n $f ]] && echo $f || echo "MISSING $c" >&2; done)
  df -m $S/me_ram | tail -1 | awk '{print "   room left: " $4 " MB"}'; /usr/bin/python3 -I $S/empty_files.py $S/me_ram/tests_$k $S/me_ram/cb_$k | tail -1; }
part a $all[1,16]; part b $all[17,32]; part c $all[33,-1]; part d $new
echo "CASES DONE $(date +%T)"
