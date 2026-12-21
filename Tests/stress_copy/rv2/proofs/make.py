# takes copies of the second reviewers' proof scripts that work in my own folders (their folders stay as they are)
import os, shutil, glob
RV = '/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/review2'
M = '/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs'
S = '/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad'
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
