#!/bin/zsh
# r_args.sh BINARY OUTDIR : the reviewer's scenarios that need arguments, one after the other
E=$1; O=$2; mkdir -p $O
S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad
A=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/audit2/review
export EXE_UNDER_TEST=$E TDIR=$S/me_ram2 OLD_EXE=$A/v121/.build/release/exfat-doctor
one() { local n=$1; shift; local t=$SECONDS; perl -e 'alarm 1500; exec @ARGV' /usr/bin/python3 -I $A/tests/$1 $@[2,-1] > $O/$n.out 2>&1; echo "$n $(( SECONDS - t ))s rc=$?"; }
for k in 1 2 3 4; do one b13_$k b13_kill9.py $k & done; wait
for k in 11 12 13 14; do one b13b_$k b13b_kill9.py $k for k in 11 12 13 14; do one b13b_$k b13b_kill9.py $k & done; wait done; wait
for k in 5 6; do one b13_bad_$k b13_kill9.py $k bad & done; wait
for k in 15 16; do one b13b_bad_$k b13b_kill9.py $k bad & done; wait
