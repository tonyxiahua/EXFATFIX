# --tag, one log folder for two copies, two disks of the same name after 1.2.1, lists of another copy, place.json missing
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('l01', SCR)
def say(t, s, dst, log, r, tag='copy'):
    tr = truth(s, dst, log, r, tag=tag); ex = extra(s, dst)
    print('%-66s %s' % (t, brief(r)[:260]))
    if tr: print('       COMPLAINT', str(tr)[:400])
    if ex: print('       EXTRA', [ascii(x) for x in ex[:6]])
    ps = [q for q in probs(log, tag) if q[0] != 'same_disk']
    if ps: print('       problems', [(a, b[:90], c) for a, b, c in ps[:5]])
s1, s2 = d + '/disk1/src', d + '/disk2/src'
for s, x in ((s1, b'one'), (s2, b'two')):
    put(s, 'same/same.mov', b'the same in both' * 100); put(s, 'DCIM/IMG_0001.JPG', x * 1000, mtime=1_700_000_000 + (x == b'two') * 500); put(s, 'DCIM/IMG_0002.JPG', x * 1000, mtime=1_700_000_100)
    put(s, 'only %s.txt' % x.decode(), x); put(s, 'bad.mov', x * 50)
# two sources into one place: the first with 1.2.1 (no source.json), the second with 1.2.2
w = newdir('w_two', d); t, l = w + '/dst', w + '/log'
os.chmod(s1 + '/bad.mov', 0); r = old(s1, t, l); print('1.2.1 first source: rc', r.rc); os.chmod(s1 + '/bad.mov', 0o644)
before = contents(t)
r = new(s2, t, l); say('second source with the place and the lists of the first (1.2.1)', s2, t, l, r)
print('       of the first one lost:', [v for k, v in before.items() if k not in contents(t)])
v = check(t, l); print('       verify alone rc', v.rc, v.out.strip().split('\n')[-1][:150])
print(d)
