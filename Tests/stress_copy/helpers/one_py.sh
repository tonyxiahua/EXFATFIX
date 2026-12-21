#!/bin/zsh
# one_py.sh TOOLS OUTNAME SCRIPT... : single cases with the Python tool, one after the other
cd /; S=${EXFAT_TEST_SCRATCH:?}; M=${EXFAT_STRESS_HOME:?}; export PYTOOLS=$1 EXE_UNDER_TEST=${EXFAT_STRESS_HOME:?}/pyexe CASE_BASE=${EXFAT_TEST_SCRATCH:?}/me_ram/cb9 TDIR=${EXFAT_TEST_SCRATCH:?}/me_ram/t9; O=$2; shift 2
for n in $@; do /usr/bin/python3 -I -B -u $M/t_cases/new/$n.py > $M/t_cases/out/$O/$n.out 2>&1; echo "$n rc=$? $(date +%T)"; done
echo ONE DONE
