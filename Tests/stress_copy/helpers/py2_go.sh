#!/bin/zsh
cd /; M=${EXFAT_STRESS_HOME:?}; S=${EXFAT_TEST_SCRATCH:?}
export PYTOOLS=$M/pysnap2
L=(); for f in $M/t_cases/out/r9/*.out; do n=${f:t:r}; [[ -f $M/t_cases/new/$n.py ]] && L+=($M/t_cases/new/$n.py); done
LIMIT=900 TDIR=$S/me_ram2/tests CASE_BASE=$S/me_ram2/cb zsh $M/run_cases.sh $M/pyexe $M/t_cases/out/py2 4 $L
echo "PY CASES DONE"
