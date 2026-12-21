#!/bin/zsh
# one.sh NAME: called by run.sh
R=${EXFAT_STRESS_HOME:?}/rv
t=$(date +%s)
perl -e "alarm shift; exec @ARGV" $LIMIT /usr/bin/python3 -I -B $R/tests/$1.py > $OUT/$1.txt 2>&1
echo "$1 rc=$? $(( $(date +%s) - t ))s $(wc -l < $OUT/$1.txt) lines"
