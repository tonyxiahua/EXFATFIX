# takes copies of the counter-checkers' own scripts that work in my folders (theirs stay as they are)
import os, glob, sys
RV = '/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/review2'
M = '/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs'
S = '/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad'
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
