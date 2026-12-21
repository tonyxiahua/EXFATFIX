# copy and lists moved to another place or disk, together or only one of them; in between the source changes, or the copy did not arrive whole
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d, h = newdir('e01', SCR), newdir('e01', BASE)
src = d + '/src'
def fresh_src():
    global src
    src = newdir('src', d); small_tree(src, n=8); put(src, 'film/a.mov', b'A' * 50000); put(src, 'film/b.mov', b'B' * 50000, mtime=1_700_000_100); put(src, 'film/c.mov', b'C' * 50000, mtime=1_700_000_200)
def say(t, r, dst, log, had=None):
    tr = truth(src, dst, log, r); ex = extra(src, dst)
    ps = [q for q in probs(log, cap=400) if q[0] != 'same_disk']
    print('  %-60s %s' % (t, brief(r)))
    if tr: print('       COMPLAINT', str(tr)[:500])
    if ex: print('       EXTRA', [ascii(x) for x in ex[:6]])
    if ps: print('       problems', ps[:5])
    if had is not None:
        lost = [v for k, v in had.items() if k not in contents(dst)]
        if lost: print('       LOST', lost)
    v = check(dst, log); print('       verify alone', v.rc, v.out.strip().split('\n')[-1][-160:] if v.rc else '')
for maker in (old, new):
    print('=====', 'made by 1.2.1' if maker is old else 'made by 1.2.2')
    fresh_src(); w = newdir('w', d)
    r = maker(src, w + '/dst', w + '/log'); assert r.rc == 0
    if maker is old:
        t = newdir('t', h); cp(w + '/dst', t + '/dst'); cp(w + '/log', t + '/log'); flip(t + '/dst/film/b.mov', 1000); had = contents(t + '/dst')
        say('1.2.1 list, other disk, one byte wrong, app flow (verify)', new(src, t + '/dst', t + '/log'), t + '/dst', t + '/log', had)
        say('   the same again', new(src, t + '/dst', t + '/log'), t + '/dst', t + '/log', had)
    # 1 both moved within the disk (renamed folder above)
    m = newdir('moved', d); os.rename(w, m + '/w'); w = m + '/w'
    say('both moved on the same disk', new(src, w + '/dst', w + '/log'), w + '/dst', w + '/log')
    # 2 both copied to another disk (Finder: dates stay)
    t = newdir('t', h); cp(w + '/dst', t + '/dst'); cp(w + '/log', t + '/log')
    say('both copied to another disk', new(src, t + '/dst', t + '/log'), t + '/dst', t + '/log')
    # 3 the copy arrived damaged: one file cut, one with other content of the same size and date, one missing
    t = newdir('t', h); cp(w + '/dst', t + '/dst'); cp(w + '/log', t + '/log')
    p = t + '/dst/film/a.mov'; wr(p, b'A' * 20000); os.utime(p, (1_700_000_000, 1_700_000_000))
    flip(t + '/dst/film/b.mov', 1000); os.rename(t + '/dst/film/c.mov', t + '/c.away')
    had = contents(t + '/dst')
    say('copied to another disk, three files bad there (no verify)', new(src, t + '/dst', t + '/log', verify=False), t + '/dst', t + '/log', had)
    say('  the same again, with verify', new(src, t + '/dst', t + '/log'), t + '/dst', t + '/log', had)
    # 4 only the copy moved, new lists
    t = newdir('t', h); cp(w + '/dst', t + '/dst')
    say('only the copy moved, no lists', new(src, t + '/dst', t + '/log'), t + '/dst', t + '/log')
    # 5 only the lists moved, the copy begun anew
    t = newdir('t', h); cp(w + '/log', t + '/log')
    say('only the lists moved, empty destination', new(src, t + '/dst', t + '/log'), t + '/dst', t + '/log')
    # 6 both moved, and the source has a newer version of one file, and one file is gone there
    t = newdir('t', h); cp(w + '/dst', t + '/dst'); cp(w + '/log', t + '/log')
    put(src, 'film/a.mov', b'a' * 60000, mtime=1_700_100_000); os.rename(src + '/film/c.mov', d + '/c.away_%d' % time.time_ns())
    had = contents(t + '/dst')
    say('moved to another disk, then a newer version on the source', new(src, t + '/dst', t + '/log'), t + '/dst', t + '/log')
    print('       what was there before and is not now:', [v for k, v in had.items() if k not in contents(t + '/dst')])
    # 7 the first place is used again with the old lists
    say('back to the first place', new(src, w + '/dst', w + '/log'), w + '/dst', w + '/log')
print(d, h)
