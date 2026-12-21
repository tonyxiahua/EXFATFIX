#!/bin/zsh
# run.sh BINARY OUTDIR JOBS LIMIT NAME…   runs tests/NAME.py with that binary, output to OUTDIR/NAME.txt
cd /
export EXE=$1 OUT=$2 LIMIT=$4; J=$3; shift 4
mkdir -p $OUT
print -l $* | xargs -P $J -n 1 zsh ${EXFAT_STRESS_HOME:?}/rv/one.sh
