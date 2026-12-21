#!/bin/zsh
cd /
n=${1:gs,/,_,}
EXE=${EXFAT_STRESS_HOME:?}/bin/ed_18a EXE_UNDER_TEST=${EXFAT_STRESS_HOME:?}/bin/ed_18a /usr/bin/perl -e 'alarm shift; exec @ARGV' 1500 /usr/bin/python3 -I ${EXFAT_STRESS_HOME:?}/rv2/proofs/$1.py > ${EXFAT_STRESS_HOME:?}/rv2/out/ed_18a_more/$n.txt 2>&1
echo "rc $?" >> ${EXFAT_STRESS_HOME:?}/rv2/out/ed_18a_more/$n.txt
