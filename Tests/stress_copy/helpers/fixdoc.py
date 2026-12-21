import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
p = (_EXFAT_STRESS_HOME + '/patch/py3_points.py')
t = open(p, encoding='utf-8').read()
q = '"' * 3
a = 'it can have been saved again exactly that much later.' + q + '\nimport sys'
assert t.count(a) == 1
t = t.replace(a, 'it can have been saved again exactly that much later.\n6. "._" files on exFAT have no attributes of their own: EPERM when they are asked for is no problem.\n'
              '7. A list of the version before 2026-12-11 without the log beside it: all large files are copied again.' + q + '\nimport sys')
open(p, 'w', encoding='utf-8').write(t)
