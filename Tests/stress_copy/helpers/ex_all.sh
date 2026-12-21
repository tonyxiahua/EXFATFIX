#!/bin/zsh
# ex_all.sh LABEL EXE : all test scripts of the read-out's builder with this build (two rows at the same time)
L=$1; E=$2; X=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/extract; cd /
mkdir -p $X/tests/out/$L
(zsh $X/tests/rundc.sh $L $E t00_healthy x16 x7 d01 d05 d06 d07 d09 d14 d17 "d18 D18 D19 D20 D20z" d22 d22b d29 d31 x1 x3 x14) &
zsh $X/tests/runall2.sh $L $E own places a01_healthy a02_dates b05_files b06_folders b07_short_chain b09_boot b10_one_byte c01_old_cases c02_old_faults d01_views d03_more_views d05_crosslinked d06_stale_first e01_lists_paths e02_lists e03_paths e04b_folder_name e05_edited e06_one_log e07_problems_gone f01_names g02b_partial h01_collisions h02_trash i01_stop i02_newlog i03_stop_early j01_badspots j02_short_reads k04_locked m01_more p02_silent rv_e01_extract_silent rv_e02_extract_repaired rv_e03_copied_typo rv_e04_more_silent rv_e05_hostile_names rv_e06_more k01_dest "p01_big_slow 4gb" "k03_pulled_small HFS+J 4,14" "z01_fuzz raw 300 5" "z01_fuzz fields 300 5"
wait
echo "EX ALL DONE $(date +%H:%M:%S)"
