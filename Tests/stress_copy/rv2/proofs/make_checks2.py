import os, glob
RV = '/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/review2'
M = '/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs'
S = '/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad'
d = M + '/reader_check'; os.makedirs(d, exist_ok=True)
for p in sorted(glob.glob(RV + '/reader_check/*.py')):
    if os.path.basename(p).startswith('patch'): continue
    s = open(p, encoding='utf-8').read()
    for a, b in ((RV + '/reader_check/', d + '/'), ("'" + RV + "/reader_check'", "'" + d + "/base'"), ('scratchpad/rv2_reader_check', 'scratchpad/me_rv2/reader_check')): s = s.replace(a, b)
    open(d + '/' + os.path.basename(p), 'w', encoding='utf-8').write(s)
os.makedirs(S + '/me_rv2/reader_check', exist_ok=True); os.makedirs(d + '/base/new', exist_ok=True); os.makedirs(d + '/new', exist_ok=True)
