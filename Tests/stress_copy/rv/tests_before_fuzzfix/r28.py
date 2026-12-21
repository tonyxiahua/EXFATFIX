import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read()); import unicodedata
rnd = random.Random(128); W = place('r28', True); HEAD = 'status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\tdst_mtime\tbad_bytes\n'
def ex(img, n, extra=(), inj=None): r = go(['extract', W + '/' + img, W + '/out' + n, '--log', W + '/log' + n] + list(extra), inj); r.p = problems(W + '/log' + n, 'extract'); r.t = tree(W + '/out' + n) if os.path.exists(W + '/out' + n) else None; return r
def line(r): return 'rc %s | %s%s | problems %s | files %s' % (r.rc, (r.out.strip().split('\n') or [''])[-1], (' ERR ' + r.err.strip()) if r.err.strip() else '', r.p, r.t)
def clist(n, rows, finished=True, source=None, code=0):
    d = W + '/c' + n; os.makedirs(d)
    with open(d + '/copy.manifest.tsv', 'w') as f: f.write(HEAD + ''.join('%s\t%d\t1700000000\t1700000000\t1\t-\t%s\t%s\t1700000000.000\t%d\n' % (s, z, p, p, b) for s, p, z, b in rows))
    if finished is not None: json.dump(dict(finished=finished, code=code, problems=0, when=''), open(d + '/copy.result.json', 'w'))
    if source: json.dump(source, open(d + '/copy.source.json', 'w'))
    return d + '/copy.manifest.tsv'
say('== R28 extract: the person puts the complete file in place of the damaged one; a later try reads more'); v = Vol(W + '/a.img'); v.free = 700; good = rnd.randbytes(3_000_000); e = v.file('clip.mov', good); at = v.at(v.last); v.root(e); v.done()
bad = lambda n: 'pread|p=/a.img|a=%d|b=%d|err=5' % (at + (1 << 20), at + (1 << 20) + n)
r = ex('a.img', 'a', inj=bad(65536), extra=['--path', 'clip.mov']); say('   1st: 64 KiB unreadable:', line(r)); os.rename(W + '/outa/clip.mov', W + '/damaged_one.mov'); wr(W + '/outa/clip.mov', good)
r = ex('a.img', 'a', inj=bad(65536), extra=['--path', 'clip.mov']); say('   good file put there; same bad spot:', line(r), '| still good', h(W + '/outa/clip.mov') == h(good)); r = ex('a.img', 'a', inj=bad(4096), extra=['--path', 'clip.mov']); say('   only 4 KiB unreadable now:', line(r), '| good one anywhere', any(h(W + '/outa/' + f) == h(good) for f in os.listdir(W + '/outa')))
say('== R29 --path that matches nothing / lies in a folder that cannot be read'); v = Vol(W + '/b.img'); v.free = 700; sub = v.folder('Wedding', v.file('a.mov', b'a' * 1000)); bb = v.at(v.last); v.root(sub, v.file('z.mov', b'z' * 1000)); v.done()
r = ex('b.img', 'b1', ['--path', 'Weding']); say('   typo:', line(r)); r = ex('b.img', 'b2', ['--path', 'Wedding/a.mov'], 'pread|p=/b.img|a=%d|b=%d|err=5' % (bb, bb + 32768)); say('   folder Wedding unreadable, --path Wedding/a.mov:', line(r)); r = ex('b.img', 'b3', ['--path', 'Wedding'], 'pread|p=/b.img|a=%d|b=%d|err=5' % (bb, bb + 32768)); say('   the same, --path Wedding:', line(r)); r = ex('b.img', 'b4', ['--path', 'Wedding/a.mov', '--path', 'Wedding/b.mov']); say('   one of two paths is wrong:', line(r))
say('== R30 --copied with a missing list / without result.json'); v = Vol(W + '/c.img'); v.root(v.file('a.mov', b'a' * 20000), v.file('b.mov', b'b' * 30000)); v.done(); ok = [('OK', 'a.mov', 20000, 0)]
for tag, p in (('right list', clist('1', ok)), ('list that does not exist', W + '/c1/copy.manifst.tsv'), ('list without result.json', clist('2', ok, None)), ('copy not finished (stopped)', clist('3', ok, False))): n = 'c' + tag[:12].replace(' ', ''); r = ex('c.img', n if not os.path.exists(W + '/out' + n) else n + 'x', ['--copied', p]); say('   %s:' % tag, line(r)); say('       it says:', [l for l in r.out.split('\n') if 'finished' in l or '拷贝' in l])
say('== R31 a file that is DAMAGED in the copy; the read-out from the raw disk could have it whole'); r = ex('c.img', 'd', ['--copied', clist('4', [('DAMAGED', 'a.mov', 20000, 4096), ('OK', 'b.mov', 30000, 0)], code=1)]); say('   DAMAGED a.mov:', line(r)); say('       it says:', r.out.strip().split('\n')[-3:])
r = ex('c.img', 'd2', ['--copied', clist('5', [('SHORT', 'a.mov', 20000, 4096), ('OK', 'b.mov', 30000, 0)], code=1)]); say('   SHORT a.mov:', line(r))
say('== R32 copy of one folder whose name has an accent')
for form in ('NFC', 'NFD'):
    for disk in ('NFC', 'NFD'):
        n = 'f_%s_%s' % (form, disk); v = Vol(W + '/%s.img' % n); v.root(v.folder(unicodedata.normalize(disk, 'Café'), v.file('a.mov', b'a' * 5000) + v.file('b.mov', b'b' * 6000))); v.done(); r = ex(n + '.img', n, ['--copied', clist(n, [('OK', 'a.mov', 5000, 0)], source=dict(format='exfat', bytes=1, folder=unicodedata.normalize(form, 'Café'), volume='X'))]); say('   source.json %s, on the disk %s, b.mov is lacking in the copy:' % (form, disk), line(r))
n = 'g'; v = Vol(W + '/g.img'); v.root(v.folder('Wedding', v.file('a.mov', b'a' * 5000) + v.file('b.mov', b'b' * 6000))); v.done(); r = ex('g.img', n, ['--copied', clist(n, [('OK', 'a.mov', 5000, 0)], source=dict(format='exfat', bytes=1, folder='wedding', volume='X'))]); say('   source.json "wedding", on the disk "Wedding":', line(r))
say(W)
