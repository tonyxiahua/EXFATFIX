# takes copies of the second reviewers' proof scripts that work in my own folders (their folders stay as they are)
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md"); _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import os, shutil, glob
RV = (_EXFAT_STRESS_OLD + '/review2')
M = (_EXFAT_STRESS_HOME + '/rv2/proofs')
S = (_EXFAT_TEST_SCRATCH)
def take(src, dst, pairs):
    os.makedirs(dst, exist_ok=True)
    for p in sorted(glob.glob(src + '/*.py') + glob.glob(src + '/*.sh')):
        if not os.path.isfile(p): continue
        s = open(p, encoding='utf-8').read()
        for a, b in pairs: s = s.replace(a, b)
        open(dst + '/' + os.path.basename(p), 'w', encoding='utf-8').write(s)
take(RV + '/reader', M + '/reader', [(RV + '/reader/', M + '/reader/'), ("'" + RV + "/reader'", "'" + M + "/reader/base'"), ('scratchpad/rv2_reader', 'scratchpad/me_rv2/reader')])
take(RV + '/machine/min', M + '/machine', [(RV + '/machine/min/', M + '/machine/'), ('scratchpad/rv2_machine/min', 'scratchpad/me_rv2/machine')])
take(RV + '/lists', M + '/lists', [(RV + '/lists/', M + '/lists/'), (RV + '/lists', M + '/lists'), ('scratchpad/rv2_lists', 'scratchpad/me_rv2/lists')])
for d in ('reader', 'machine', 'lists'): os.makedirs(S + '/me_rv2/' + d, exist_ok=True)
os.makedirs(M + '/reader/base/new', exist_ok=True); os.makedirs(M + '/lists/t/new', exist_ok=True)
