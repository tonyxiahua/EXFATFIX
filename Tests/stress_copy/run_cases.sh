#!/bin/zsh
# run_cases.sh BINARY OUTDIR JOBS SCRIPT...   runs the testers' scripts (my copies) against a binary
E=$1; O=$2; J=$3; shift 3; mkdir -p $O
export EXE_UNDER_TEST=$E
print -l "$@" | xargs -P $J -n 1 /bin/zsh ${EXFAT_STRESS_HOME:?}/one_case.sh $O
