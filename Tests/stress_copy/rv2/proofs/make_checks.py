# takes copies of the counter-checkers' own scripts that work in my folders (theirs stay as they are)
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md"); _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import os, glob, sys
RV = (_EXFAT_STRESS_OLD + '/review2')
M = (_EXFAT_STRESS_HOME + '/rv2/proofs')
S = (_EXFAT_TEST_SCRATCH)
def take(src, dst, pairs):
    os.makedirs(dst, exist_ok=True)
    for p in sorted(glob.glob(src + '/*.py')):
        if os.path.basename(p).startswith('patch'): continue
        s = open(p, encoding='utf-8').read()
        for a, b in pairs: s = s.replace(a, b)
        open(dst + '/' + os.path.basename(p), 'w', encoding='utf-8').write(s)
for g in ('machine', 'lists'):
    n = g + '_check'
    pairs = [(RV + '/' + n + '/', M + '/' + n + '/'), ('scratchpad/rv2_' + n, 'scratchpad/me_rv2/' + n)]
    take(RV + '/' + n + '/mine', M + '/' + n + '/mine', pairs); take(RV + '/' + n + '/theirs', M + '/' + n + '/theirs', pairs)
    os.makedirs(S + '/me_rv2/' + n, exist_ok=True); os.makedirs(M + '/' + n + '/t/new', exist_ok=True); os.makedirs(M + '/' + n + '/big', exist_ok=True)
