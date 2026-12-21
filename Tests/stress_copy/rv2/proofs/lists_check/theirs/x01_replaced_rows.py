# the newer Python tool writes REPLACED rows for what the person has changed in the copy; then 1.2.2 goes on
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('x01', BASE); w = d; s, t, l = w + '/src', w + '/dst', w + '/log'
for n in ('a.mov', 'b.mov', 'c.mov'): put(s, 'film/' + n, n[:1].encode() * 5000)
r = py(PY2, s, t, l, ['--tag', 'copy']); print('py2 rc', r.rc); wr(t + '/film/b.mov', b'edited by the person' * 400); os.rename(t + '/film/c.mov', d + '/c.away')
r = py(PY2, s, t, l, ['--tag', 'copy']); print('py2 again rc', r.rc, (r.out + r.err).strip()[-250:])
for x in open(l + '/copy.manifest.tsv').read().split('\n')[-7:]: print('   ', x[:170])
print('in the copy', tree(t)); ed = get(t + '/film/b.mov')[:12]
for k in range(2):
    r = new(s, t, l); v = check(t, l); print('1.2.2:', brief(r), '| verify', v.rc, [(a, b[:80], c) for a, b, c in probs(l) if a != 'same_disk']); print('   in the copy', {x: get(t + '/' + x)[:12] for x in tree(t) if os.path.isfile(t + '/' + x)})
print(d)
