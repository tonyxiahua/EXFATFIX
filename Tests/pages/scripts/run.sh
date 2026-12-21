#!/bin/zsh
# run.sh OUT SCENARIO [PHASE]: one scenario with a home folder of its own.  BIN=FOLDER: with the programs that were put there.
D=${0:A:h}
R=$1/$2
mkdir -p $R/home/Library
[[ $3 == again ]] || : > $R/faults.txt          # (again: at once, while what was started before is still at work)
: > $R/table.tsv
cd /
# (in some of them the Mac is taken to another time zone)
case "$2 $3" in "k_tz tokyo"|"k_zone tokyo") export TZ=Asia/Tokyo;; "k_tz "*|"k_zone "*) export TZ=Asia/Shanghai;; esac
CFFIXED_USER_HOME=$R/home HOME=$R/home VM_TABLE=$R/table.tsv VM_FAULTS=$R/faults.txt ASK=$D/ask.py VM_LIB=$D/vm.dylib DYLD_INSERT_LIBRARIES=$D/vm.dylib \
  $BIN/PageTest $2 $1 $3 2>&1 | tee -a $R/output.txt
exit $pipestatus[1]
