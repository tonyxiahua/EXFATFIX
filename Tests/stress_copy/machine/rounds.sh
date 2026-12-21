#!/bin/zsh
# rounds.sh OUTFILE PAR "PROFILE FIRST LAST" ... : plays them in pieces of 600 episodes; in between the files of the finished ones are emptied (nothing is deleted)
M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/machine; V=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/me_machine/vol
O=$1; N=$2; shift 2; cd /
for x in $@; do
  set -- ${=x}; a=$2
  while (( a < $3 )); do
    b=$(( a + 600 < $3 ? a + 600 : $3 ))
    echo "== $1 $a $b  $(date +%T)" >> $O
    /usr/bin/python3 -I $M/machine.py play $a $b $N $1 >> $O 2>&1
    /usr/bin/python3 -I $M/empty_vols.py $V/sA $V/sX $V/dA $V/dH >> $O
    a=$b
  done
done
echo "ROUNDS DONE $(date +%T)" >> $O
