#!/bin/zsh
# run.sh BINARY OUTDIR JOBS LIMIT NAME…   runs tests/NAME.py with that binary, output to OUTDIR/NAME.txt
cd /
export EXE=$1 OUT=$2 LIMIT=$4; J=$3; shift 4
mkdir -p $OUT
print -l $* | xargs -P $J -n 1 zsh /Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv/one.sh
