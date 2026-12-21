#!/bin/zsh
# many.sh SCRIPT FROM PER_PROCESS PROCESSES TAG [more args]: random lives in parallel, output in reader/new/TAG_k.txt
cd /; B=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/review2/reader
for k in $(seq 0 $(($4 - 1))); do nice -n 10 /usr/bin/python3 -I $B/$1 $(($2 + k * $3)) $(($2 + (k + 1) * $3)) ${@:6} > $B/new/$5_$k.txt 2>&1 & done; wait
