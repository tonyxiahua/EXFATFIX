#!/bin/zsh
# rest.sh BINARY OUTDIR : the macOS checker's tests that were not run before
S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine
export EXE_UNDER_TEST=$1 TBASE=$S/me_mac/t; O=$2; mkdir -p $O
for a in "a1_exfat_like" "h4_finderinfo" "k1_many 30000" "n4_bytes" "p1_old_tests" "p2_torture" "v1_whole_volume" "w1_below" "w5_readonly" "z6_links" "n3_random_pairs 5 150" "n3_random_pairs 6 150"; do zsh $M/mac/one.sh $O ${=a}; done
echo done
