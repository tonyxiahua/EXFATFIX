#!/bin/zsh
cd /
n=${1:gs,/,_,}
EXE=${EXFAT_STRESS_HOME:?}/bin/mg_18b_rel EXE_UNDER_TEST=${EXFAT_STRESS_HOME:?}/bin/mg_18b_rel /usr/bin/perl -e 'alarm shift; exec @ARGV' 1500 /usr/bin/python3 -I ${EXFAT_STRESS_HOME:?}/rv2/proofs/$1.py > ${EXFAT_STRESS_HOME:?}/rv2/out/r18b/$n.txt 2>&1
echo "rc $?" >> ${EXFAT_STRESS_HOME:?}/rv2/out/r18b/$n.txt
