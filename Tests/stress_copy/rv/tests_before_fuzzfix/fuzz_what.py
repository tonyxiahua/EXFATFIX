import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import os
os.environ['EXES'] = 'x'; os.environ['SEED'] = '4'
src = open((_EXFAT_STRESS_HOME + '/rv/tests/fuzz3.py')).read().split('stat = {}; keep = []')[0]
exec(src)
W4 = [l for l in lines(C + '/out/fuzz4.txt') if l.startswith('/Volumes')][-1]; B = C + '/fixtry/.build/debug/exfat-doctor'
def fs(D): return {os.path.relpath(os.path.join(a, f), D): h(os.path.join(a, f)) for a, _, fl in os.walk(D) for f in fl}
R0 = {}
for d in sorted(os.listdir(C + '/t')):
    if d.startswith('fuzzref'): R0 = fs(C + '/t/' + d + '/o')
n = 0; kinds = {}
for d in sorted(os.listdir(W4)):
    D = W4 + '/' + d
    if not os.path.isdir(D): continue
    try: code = json.loads(rd(D + '/l1/extract.result.json'))['code']
    except Exception: continue
    if code: continue
    F = fs(D + '/o1'); miss = [k for k in R0 if F.get(k) != R0[k]]
    if not miss or not any(k not in F for k in miss): continue
    j = json.loads(rd(D + '/check1.json'))
    if j['unclaimedBytes'] or j['verdict']['level'] == 'damaged': continue
    _, what = mutate(random.Random(4 * 1000003 + int(d)))
    new = [k for k in F if k not in R0]; key = tuple(sorted({w[0] for w in what})); kinds.setdefault(key, []).append((d, what, [m for m in miss if m not in F][:2], new[:2], len(miss)))
for k, v_ in sorted(kinds.items(), key=lambda x: -len(x[1])): say(len(v_), k); [say('      ', *x) for x in v_[:3]]
