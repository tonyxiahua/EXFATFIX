#!/bin/zsh
# one_case.sh OUTDIR SCRIPT
n=$(basename $2 .py); cd /; s=$(date +%s)
nice -n 5 /usr/bin/python3 -I /Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/with_limit.py ${LIMIT:-600} $2 > $1/$n.out 2>&1; r=$?
echo "$n $(( $(date +%s) - s ))s rc=$r"
