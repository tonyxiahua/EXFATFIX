#!/bin/zsh
# one_py.sh TOOLS OUTNAME SCRIPT... : single cases with the Python tool, one after the other
cd /; S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; export PYTOOLS=$1 EXE_UNDER_TEST=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/pyexe CASE_BASE=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/me_ram/cb9 TDIR=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/me_ram/t9; O=$2; shift 2
for n in $@; do /usr/bin/python3 -I -B -u $M/t_cases/new/$n.py > $M/t_cases/out/$O/$n.out 2>&1; echo "$n rc=$? $(date +%T)"; done
echo ONE DONE
