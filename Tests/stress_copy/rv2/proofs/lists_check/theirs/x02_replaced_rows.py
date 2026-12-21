# REPLACED rows as the newer Python tool writes them (what the person has put in the place of a copied file); then 1.2.2 goes on
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('x02', BASE)
for what in ('file still on the source', 'file gone from the source'):
    w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'
    for n in ('a.mov', 'b.mov', 'c.mov'): put(s, 'film/' + n, n[:1].encode() * 5000)
    r = py(PY2, s, t, l, ['--tag', 'copy']); E = b'edited by the person' * 400; wr(t + '/film/b.mov', E); m = os.stat(t + '/film/b.mov').st_mtime; b = os.lstat(s + '/film/b.mov')
    with open(l + '/copy.manifest.tsv', 'a') as f: f.write('REPLACED\t5000\t1700000000\t1700000000\t%d\t%s\tfilm/b.mov\tfilm/b.mov\t%.3f\t0\t-\n' % (b.st_ino, hashlib.sha256(E).hexdigest(), m))
    r = py(PY2, s, t, l, ['--tag', 'copy']); print(what, '| py2 itself goes on: rc', r.rc, tree(t), [x[:40] for x in open(l + '/copy.manifest.tsv').read().split('\n')[4:-1]])
    if what.startswith('file gone'): os.rename(s + '/film/b.mov', w + '/b.away')
    for k in range(2):
        r = new(s, t, l); v = check(t, l); print('   1.2.2:', brief(r), '| verify', v.rc, [(a, b_[:80], c) for a, b_, c in probs(l) if a != 'same_disk'], {x: get(t + '/' + x)[:8] for x in tree(t) if os.path.isfile(t + '/' + x)})
print(d)
