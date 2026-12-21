#!/bin/zsh
# after the scripted cases: random lives with the same Python tools
cd /
until grep -q "PY CASES DONE" ${EXFAT_TEST_SCRATCH:?}/st15/py9a_cases.log; do sleep 5; done
zsh ${EXFAT_TEST_SCRATCH:?}/py_lives.sh ${EXFAT_STRESS_HOME:?}/pyz9a ${EXFAT_STRESS_HOME:?}/rv2/out/lives_py9a 850000 50 8 ${EXFAT_TEST_SCRATCH:?}/me_ram2/pl9 > ${EXFAT_TEST_SCRATCH:?}/st15/py_lives_9a.log 2>&1
