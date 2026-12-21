#!/bin/zsh
# one.sh NAME: called by run.sh
R=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv
t=$(date +%s)
perl -e "alarm shift; exec @ARGV" $LIMIT /usr/bin/python3 -I -B $R/tests/$1.py > $OUT/$1.txt 2>&1
echo "$1 rc=$? $(( $(date +%s) - t ))s $(wc -l < $OUT/$1.txt) lines"
