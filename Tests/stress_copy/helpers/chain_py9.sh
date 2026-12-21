#!/bin/zsh
# after the scripted cases: random lives with the same Python tools
cd /
until grep -q "PY CASES DONE" /private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/st15/py9a_cases.log; do sleep 5; done
zsh /private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/py_lives.sh /Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/pyz9a /Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/out/lives_py9a 850000 50 8 /private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/me_ram2/pl9 > /private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/st15/py_lives_9a.log 2>&1
