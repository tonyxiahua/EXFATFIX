#!/bin/zsh
cd /
n=${1:gs,/,_,}
EXE=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/bin/ed_18a EXE_UNDER_TEST=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/bin/ed_18a /usr/bin/perl -e 'alarm shift; exec @ARGV' 1500 /usr/bin/python3 -I /Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs/$1.py > /Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/out/ed_18a_more/$n.txt 2>&1
echo "rc $?" >> /Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/out/ed_18a_more/$n.txt
