#!/bin/zsh
# py8_go.sh TOOLS NAME : all scripted cases, then the newer ones, for the Python tool in the folder TOOLS
cd /; M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad
export PYTOOLS=$1; N=$2; B=$S/me_ram2/py_$N; mkdir -p $B/tests $B/cb $M/t_cases/out/$N
L=(); for f in $M/t_cases/out/py2/*.out; do n=${f:t:r}; [[ -f $M/t_cases/new/$n.py ]] && L+=($M/t_cases/new/$n.py); done
LIMIT=900 TDIR=$B/tests CASE_BASE=$B/cb zsh $M/run_cases.sh $M/pyexe $M/t_cases/out/$N 4 $L
/usr/bin/python3 -I $S/empty_files.py $B | tail -1
LIMIT=900 TDIR=$B/tests CASE_BASE=$B/cb zsh $M/run_cases.sh $M/pyexe $M/t_cases/out/$N 4 $M/t_cases/new/{n53_older_there,n56_trash_partly,n59_swapped,n60_creation,n61_tags_refused,n62_later_marks,n64_companions}.py
echo "PY CASES DONE $(date +%T)"
