# a picture sequence (all pictures the same size, made within two seconds) is numbered anew on the source between two runs of 1.2.2
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('v01', SCR); N = 24
def seq(s):                                           # written one after the other, as a renderer does; real dates
    os.makedirs(s + '/shot')
    for i in range(1, N + 1):
        with open('%s/shot/f%04d.dpx' % (s, i), 'wb') as f: f.write((b'picture %04d ' % i) * 500)
def have(t): return {v[:12].decode() for v in (get(t + '/' + p) for p in tree(t) if os.path.isfile(t + '/' + p)) if v[:8] == b'picture '}
def show(what, s, t, l, r, before):
    gone = sorted(before - have(t)); src = have(s)
    print('%-58s %s' % (what, brief(r)[:140])); print('      pictures that were in the copy and are in it no more: %s; of these still on the source: %s' % (gone or 'none', [g for g in gone if g in src] or 'none'))
    print('      problems/notes: %s' % [(a, b[:70], c) for a, b, c in probs(l) if a != 'same_disk'][:4], ' kept aside:', [x for x in tree(t) if '旧的' in x])
w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'; seq(s); r = new(s, t, l); b = have(t); print('run 1:', brief(r)[:100], len(b), 'pictures')
for i in (1, 2, 3): os.rename('%s/shot/f%04d.dpx' % (s, i), '%s/trash_%d' % (w, i))
for i in range(4, N + 1): os.rename('%s/shot/f%04d.dpx' % (s, i), '%s/shot/f%04d.dpx' % (s, i - 3))
r = new(s, t, l); show('1) first three taken out, the rest numbered from 1 again', s, t, l, r, b); print('      verify alone rc', check(t, l).rc)
w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'; seq(s); r = new(s, t, l); b = have(t)
for i in range(N, 0, -1): os.rename('%s/shot/f%04d.dpx' % (s, i), '%s/shot/f%04d.dpx' % (s, i + 1))
with open(s + '/shot/f0001.dpx', 'wb') as f: f.write(b'slate image ' * 500)
e = env_for('op=pread,path=/src/shot/f0008.dpx,err=5', None, dict(src=s, dst=t, log=l))
r = run(copy_args(s, t, l), env=e); show('2) a slate put in front, all numbers +1, f0008 unreadable now', s, t, l, r, b)
w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'; seq(s); r = old(s, t, l); b = have(t)
for i in (1, 2, 3): os.rename('%s/shot/f%04d.dpx' % (s, i), '%s/trash_%d' % (w, i))
for i in range(4, N + 1): os.rename('%s/shot/f%04d.dpx' % (s, i), '%s/shot/f%04d.dpx' % (s, i - 3))
r = new(s, t, l); show('3) as 1), but run 1 was version 1.2.1', s, t, l, r, b)
print(d)
