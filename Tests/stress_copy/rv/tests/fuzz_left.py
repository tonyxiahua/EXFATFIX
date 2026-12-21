import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
import re
W = [l for l in lines(C + '/out/fuzz4.txt') if l.startswith('/Volumes')][-1]; B = C + '/fixtry/.build/debug/exfat-doctor'
got = {}
for d in sorted(os.listdir(W)):
    D = W + '/' + d
    if not os.path.isdir(D): continue
    m = {}
    for j in (0, 1):
        try: m[j] = json.loads(rd(D + '/l%d/extract.result.json' % j))['code']
        except Exception: m[j] = None
    got[d] = m
base = W + '/base.img'
def fileset(D): return {os.path.relpath(os.path.join(a, f), D): h(os.path.join(a, f)) for a, _, fs in os.walk(D) for f in fs}
import tempfile
ref = place('fuzzref'); go(['extract', base, ref + '/o', '--log', ref + '/l', '--copied', W + '/00000/c/copy.manifest.tsv'], exe=B); R0 = fileset(ref + '/o'); say('files in the undamaged image', len(R0))
left = [d for d, m in got.items() if m[1] == 0]; cls = {}; ex = {}
for d in left:
    F = fileset(W + '/' + d + '/o1'); miss = [k for k in R0 if F.get(k) != R0[k]]
    if not miss: continue
    j = W + '/' + d + '/check1.json'; r = go(['check', W + '/' + d + '/i.img', '--json', j], exe=B); rep = json.loads(rd(j)); c = rep['consistency']
    key = (r.rc, 'unclaimed' if rep['unclaimedBytes'] else '-', 'lacking %s' % ('some' if any(k not in F for k in miss) else 'none'), 'different %s' % ('some' if any(k in F for k in miss) else 'none'))
    cls[key] = cls.get(key, 0) + 1; ex.setdefault(key, []).append(d)
for k, n in sorted(cls.items(), key=lambda x: -x[1]): say(n, k, ex[k][:6])
