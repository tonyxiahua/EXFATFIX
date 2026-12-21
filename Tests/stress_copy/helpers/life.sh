#!/bin/zsh
# life.sh BINARY SCRIPT SEED [copy|zone|plain] : one random life in full, on the disk in memory, with the link that the tests need
M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad
B=$S/me_ram/one/${1:t}_$3_$$; mkdir -p $B; ln -s $M/rv2/proofs/reader/base/lib $B/lib; cd /
CASE_BASE=$B EXE_UNDER_TEST=$1 /usr/bin/python3 -I $M/rv2/proofs/reader/$2 $3 $(($3+1)) v ${=4} hfs 2>&1
