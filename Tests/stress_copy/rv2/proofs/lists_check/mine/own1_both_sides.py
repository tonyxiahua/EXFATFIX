# copied and checked, then taken away on the source and in the copy as well (tidied up on both sides); or a folder renamed on the
# source, copied again under its new name, and the old one thrown out of the copy
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('own1', SCR)
def blob(seed, n=60_000): return bytes(random.Random(seed).randrange(256) for _ in range(1000)) * (n // 1000)
def src(w):
    for i, n in enumerate(['a', 'b', 'c']): put(w + '/src', 'film/%s.mov' % n, blob(i), mtime=1_700_000_000 + i * 100)
    put(w + '/src', 'old project/x.mov', blob(7)); put(w + '/src', 'old project/y.mov', blob(8))
    return w + '/src', w + '/dst', w + '/log'
def aside(*p):
    os.makedirs(d + '/away', exist_ok=True)
    for x in p: os.rename(x, d + '/away/%d %s' % (len(os.listdir(d + '/away')), os.path.basename(x)))
def show(t, s, dst, log, r):
    v = r.last('verified')
    print('   %-34s rc %s  %s' % (t, r.rc, brief(r)[:150]))
    p = [q for q in probs(log) if q[0] != 'same_disk']
    if p: print('        problems', p[:4])
    f = log + '/copy_verify.problems.tsv'
    if os.path.exists(f):
        rows = [x for x in rd(f).decode().splitlines()[1:] if x]
        if rows: print('        verify list', rows[:4])

for name in ('both sides', 'renamed, old one thrown away', 'damaged, both sides', 'copy only'):
    w = newdir('w', d); s, t, l = src(w)
    print(name)
    env = env_for('op=pread,path=/src/old project/x.mov,from=0,to=16384,err=5', None, dict(src=s, dst=t, log=l)) if name.startswith('damaged') else None
    show('first', s, t, l, new(s, t, l, env=env))
    if name == 'renamed, old one thrown away':
        os.rename(s + '/old project', s + '/Project 2024')
        show('folder renamed on the source', s, t, l, new(s, t, l))
        aside(t + '/old project')
    elif name == 'copy only': aside(t + '/old project')
    else: aside(s + '/old project', t + '/old project')
    for k in (2, 3): show('run %d afterwards' % k, s, t, l, new(s, t, l))
    c = check(t, l); print('   %-34s rc %s' % ('verify alone', c.rc), c.out.strip().splitlines()[-1][:150] if c.out.strip() else c.err[:150])
    r = new(s, w + '/dst new', w + '/log new'); print('   %-34s rc %s' % ('the same source to a new place', r.rc), truth(s, w + '/dst new', w + '/log new', r))
    print('   truth: what the source has is right in the copy:', compare(s, t) == [])
print(d)
