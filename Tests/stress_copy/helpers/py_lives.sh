#!/bin/zsh
# py_lives.sh TOOLS OUT FROM PER N BASE : random lives with the Python copier
cd /; M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine
export PYTOOLS=$1; OUT=$2; FROM=$3; PER=$4; N=$5; BASE=$6; mkdir -p $BASE
for x in "py_r24_random_life2 p24" "py_r25_random_live p25" "py_r25_random_live p25c copy" "py_r28_random_exfat p28" "py_r28_random_exfat p28z zone" "py_r20_random_life p20"; do
  set -- ${=x}; a=$1; b=$2; shift 2
  zsh $M/rv2/proofs/lives.sh $M/pyexe $OUT $BASE $a $FROM $PER $N $b $@ hfs
done
echo PY LIVES DONE
