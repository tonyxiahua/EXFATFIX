import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md"); _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import os, glob
RV = (_EXFAT_STRESS_OLD + '/review2')
M = (_EXFAT_STRESS_HOME + '/rv2/proofs')
S = (_EXFAT_TEST_SCRATCH)
d = M + '/reader_check'; os.makedirs(d, exist_ok=True)
for p in sorted(glob.glob(RV + '/reader_check/*.py')):
    if os.path.basename(p).startswith('patch'): continue
    s = open(p, encoding='utf-8').read()
    for a, b in ((RV + '/reader_check/', d + '/'), ("'" + RV + "/reader_check'", "'" + d + "/base'"), ('scratchpad/rv2_reader_check', 'scratchpad/me_rv2/reader_check')): s = s.replace(a, b)
    open(d + '/' + os.path.basename(p), 'w', encoding='utf-8').write(s)
os.makedirs(S + '/me_rv2/reader_check', exist_ok=True); os.makedirs(d + '/base/new', exist_ok=True); os.makedirs(d + '/new', exist_ok=True)
