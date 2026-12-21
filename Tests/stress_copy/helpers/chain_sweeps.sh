#!/bin/zsh
# when the short sweeps of the release build are over: every place of an error, one after the other
M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad
until grep -q "sweeps done" $M/final/r17d_rel/progress.txt; do sleep 3; done
cd /; zsh $M/sweeps.sh $M/bin/mg_18_rel $M/t_cases/out/sweeps_g "s1_src_once" "s2_src_for_ever" "s3_dst_once" "s4_log_once" "s8_short" "s9_dst_ever from item" > $M/t_cases/out/sweeps_g.txt 2>&1
/usr/bin/python3 -I $M/t_cases/sweep/sum.py $M/t_cases/out/sweeps_g/*.jsonl > $M/t_cases/out/sweeps_g_sum.txt 2>&1
echo "ALL SWEEPS DONE" >> $M/t_cases/out/sweeps_g.txt
