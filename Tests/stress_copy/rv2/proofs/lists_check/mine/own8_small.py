# small questions: .DS_Store gone on both sides; an empty folder and a link gone on both sides; a file moved to another folder on both sides
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('own8', SCR)
def base(w):
    s = w + '/src'
    for i in range(3): put(s, 'film/%d.mov' % i, bytes([65 + i]) * 5000, mtime=1_700_000_000 + i)
    put(s, 'other/x.mov', b'x' * 4000); put(s, 'film/.DS_Store', b'\0\0\0\1Bud1' + b'\0' * 6000)
    os.makedirs(s + '/empty one'); os.symlink('film', s + '/a link'); return s, w + '/dst', w + '/log'
def out(w, *p):
    os.makedirs(w + '/away', exist_ok=True)
    for x in p: os.rename(x, w + '/away/%d' % len(os.listdir(w + '/away')))
for what in ('.DS_Store', 'empty folder', 'link', 'moved to another folder on both sides', 'moved on the source, then on the copy after a run'):
    w = newdir('w', d); s, t, l = base(w); r = new(s, t, l); assert r.rc == 0
    if what == '.DS_Store': out(w, s + '/film/.DS_Store', t + '/film/.DS_Store')
    if what == 'empty folder': out(w, s + '/empty one', t + '/empty one')
    if what == 'link': out(w, s + '/a link', t + '/a link')
    if what.startswith('moved to'): os.rename(s + '/film/1.mov', s + '/other/1.mov'); os.rename(t + '/film/1.mov', t + '/other/1.mov')
    if what.startswith('moved on'):
        os.rename(s + '/film/1.mov', s + '/other/1.mov'); r = new(s, t, l); out(w, t + '/film/1.mov')
    res = []
    for k in (2, 3): r = new(s, t, l); res.append('%s %s' % (r.rc, {k: v for k, v in r.last('verified').items() if k in ('missing', 'problems') and v}))
    print('%-52s' % what, res, 'right:', compare(s, t) == [])
