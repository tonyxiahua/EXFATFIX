import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
rnd = random.Random(115); which = sys.argv[1:]
def on(x): return not which or x in which
if on('15'):
    say('== R15 2nd copy: the disk with the log folder is full')
    W = place('r15'); src, dst, log = W + '/src', W + '/dst', W + '/log'; [wr(src + '/f%d.mov' % i, rnd.randbytes(50_000)) for i in range(5)]
    r = copy(src, dst, log); say('   1st copy', brief(r), result(log)); [wr(src + '/new/n%03d.mov' % i, rnd.randbytes(2000)) for i in range(100)]
    full = ['%s|p=/log/%s|err=28' % (c, f) for c in ('write', 'pwrite') for f in ('copy.result.json', 'copy.progress.json', 'copy.problems.tsv')] + ['write|p=/log/copy.manifest.tsv|skip=40|err=28', 'write|p=/log/copy.log|skip=30|err=28', 'write|p=/log/copy.errors.tsv|err=28']
    r = copy(src, dst, log, full); say('   2nd copy, log disk full', brief(r), '| last messages', [x['message'][:120] for x in r.ev if x.get('event') == 'log'][-3:]); say('   files in the copy', len(tree(dst)), 'of 105 | result.json', result(log))
    v = verify(dst, log); say('   verify rc', v.rc, v.out.strip()); v = verify(dst, log, True); say('   verify --fresh rc', v.rc, v.out.strip())
    # the same, but only the result file cannot be replaced (control)
    say('   log dir now:', sorted(os.listdir(log)))
if on('15b'):
    say('== R15b the same on a really full small disk'); W = place('r15b', True); M = W + '/m'; os.makedirs(M); subprocess.run(['hdiutil', 'create', '-quiet', '-size', '12m', '-fs', 'HFS+', '-volname', 'RC15', W + '/s.dmg'], check=True)
    dev = subprocess.run(['hdiutil', 'attach', '-nobrowse', '-mountpoint', M, W + '/s.dmg'], capture_output=True, text=True, check=True).stdout.split()[0]
    try:
        T = place('r15b'); src, dst, log = T + '/src', T + '/dst', M + '/log'; [wr(src + '/f%d.mov' % i, rnd.randbytes(50_000)) for i in range(5)]; r = copy(src, dst, log); say('   1st copy', brief(r)); [wr(src + '/new/n%03d.mov' % i, rnd.randbytes(2000)) for i in range(300)]
        fs3 = [open(M + '/' + x, 'wb', buffering=0) for x in 'abc']
        for f, bl in zip(fs3, (65536, 4096, 512)):
            with f:
                try:
                    while True: f.write(bytes(bl))
                except OSError: pass
        r = copy(src, dst, log); say('   2nd copy', brief(r), [x['message'][:140] for x in r.ev if x.get('event') == 'log'][-2:]); say('   files in the copy', len(tree(dst)), 'of 305 | result.json', result(log)); [os.truncate(M + '/' + x, 0) for x in 'abc']; v = verify(dst, log); say('   room again; verify rc', v.rc, v.out.strip(), v.err.strip())
        r = copy(src, dst, log); say('   copy --verify with room', brief(r), 'files', len(tree(dst)))
    finally: say(subprocess.run(['hdiutil', 'detach', dev], capture_output=True, text=True).stdout.strip())
if on('16'):
    say('== R16 log folder of version 1.2.1 (8 columns, no source.json); then another card of the same name')
    W = place('r16'); dst, log = W + '/backup/Untitled', W + '/backup/Untitled_log'; A, B = W + '/A/Untitled', W + '/B/Untitled'; a1 = wr(A + '/CLIP/C0001.MP4', rnd.randbytes(3_000_000), 1700000000); wr(A + '/CLIP/C0002.MP4', rnd.randbytes(1000), 1700000000); b1 = wr(B + '/CLIP/C0001.MP4', rnd.randbytes(4_000_000), 1710000000)
    old = (_EXFAT_STRESS_OLD + '/audit2/review/v121/.build/release/exfat-doctor'); r = go(['copy', A, dst, '--log', log, '--speed', 'full', '--verify', '--progress-json'], exe=old); say('   1.2.1 copies card A: rc', r.rc, sorted(os.listdir(log)))
    r = copy(B, dst, log); say('   1.2.2 copies card B to the same place', brief(r), [p for p in problems(log) if 'same_disk' not in p]); say('   C0001 of card A anywhere:', any(h(os.path.join(a, f)) == h(a1) for a, _, fs in os.walk(W + '/backup') for f in fs), tree(dst)); say('   verify --fresh', verify(dst, log, True).rc)
    say('   log says', [l[20:] for l in logtext(log) if 'C0001' in l or 'replac' in l.lower()][:3])
if on('17'):
    say('== R17 the Trash can be listed, the folder of a user in it cannot')
    for err, name in ((5, 'EIO'), (1, 'EPERM'), (13, 'EACCES')):
        W = place('r17_%d' % err); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/a.txt', b'a'); wr(src + '/.Trashes/501/deleted.mov', rnd.randbytes(100_000)); wr(src + '/.Trashes/502/b.mov', rnd.randbytes(1000))
        r = copy(src, dst, log, 'opendir|p=/.Trashes/501|err=%d' % err); say('   501 unreadable (%s)' % name, brief(r), 'trashUnread', r.copied['trashUnread'], [p for p in problems(log) if 'same_disk' not in p], tree(dst), '| log', [l[20:] for l in logtext(log) + errors(log) if 'rash' in l and 'START' not in l])
    for err, name in ((5, 'EIO'), (1, 'EPERM')):
        W = place('r17s_%d' % err); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/a.txt', b'a'); wr(src + '/.Trashes/501/deleted.mov', rnd.randbytes(100_000)); wr(src + '/.Trashes/501/shoot/c.mov', rnd.randbytes(100_000))
        r = copy(src, dst, log, 'opendir|p=/.Trashes/501|err=%d' % err); say('   only ONE user folder in the Trash, unreadable (%s)' % name, brief(r), 'trashUnread', r.copied['trashUnread'], problems(log), tree(dst), '| log', [l[20:] for l in logtext(log) + errors(log) if 'rash' in l and 'START' not in l and 'FINISHED' not in l])
    W = place('r17c'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/a.txt', b'a'); wr(src + '/.Trashes/501/deleted.mov', rnd.randbytes(100_000)); r = copy(src, dst, log, 'opendir|end=/.Trashes|err=1'); say('   control: .Trashes itself EPERM', brief(r), [p for p in problems(log) if 'same_disk' not in p])
if on('18'):
    say('== R18 a file written anew exactly an hour later, same size'); W = place('r18'); src, dst, log = W + '/src', W + '/dst', W + '/log'; T0 = 1764576000
    for name, dt in (('h1.dat', 3600), ('h14.dat', 14 * 3600), ('m15.dat', 900), ('m10.dat', 600), ('back1h.dat', -3600)): wr(src + '/' + name, b'OLD' * 5000, T0)
    r = copy(src, dst, log); say('   1st copy', brief(r)); os.makedirs(W + '/old')
    for name, dt in (('h1.dat', 3600), ('h14.dat', 14 * 3600), ('m15.dat', 900), ('m10.dat', 600), ('back1h.dat', -3600)): os.rename(src + '/' + name, W + '/old/' + name); wr(src + '/' + name, b'NEW' * 5000, T0 + dt)
    r = copy(src, dst, log); say('   2nd copy after new content', brief(r), {n: rd(dst + '/' + n)[:3].decode() for n in os.listdir(dst)}); v = verify(dst, log, True); say('   verify --fresh', v.rc, v.out.strip()); say('   birth times: old', [int(os.stat(W + '/old/h1.dat').st_birthtime)], 'new', [int(os.stat(src + '/h1.dat').st_birthtime)])
    # the usual way: the file is changed in place (birth time stays)
    W = place('r18b'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/db.dat', b'OLD' * 5000, T0); r = copy(src, dst, log)
    with open(src + '/db.dat', 'r+b') as f: f.write(b'NEW' * 5000)
    os.utime(src + '/db.dat', (T0 + 3600, T0 + 3600)); r = copy(src, dst, log); say('   changed in place, +1 h', brief(r), rd(dst + '/db.dat')[:3])
if on('20'):
    say('== R20 one log folder for two destinations'); W = place('r20'); src, d1, d2, log = W + '/src', W + '/d1', W + '/d2', W + '/log'; g = wr(src + '/clip.mov', rnd.randbytes(300_000)); wr(src + '/b.mov', rnd.randbytes(1000)); r = copy(src, d1, log); say('   copy to d1', brief(r))
    with open(d1 + '/clip.mov', 'r+b') as f: f.seek(1000); f.write(b'damage')
    os.utime(d1 + '/clip.mov', (1700000000, 1700000000)); r = copy(src, d2, log); say('   d1 damaged (same size and date); copy to d2 with the same log folder', brief(r)); r = copy(src, d1, log); say('   copy to d1 again', brief(r), 'd1 right:', rd(d1 + '/clip.mov') == g, '| notes', [p for p in problems(log) if 'same_disk' not in p])
    # only copies, verify never with d1
    W = place('r20b'); src, d1, d2, log = W + '/src', W + '/d1', W + '/d2', W + '/log'; g = wr(src + '/clip.mov', rnd.randbytes(300_000)); r = copy(src, d1, log, ['pread|p=/src/clip.mov|a=8192|b=12288|err=5']); say('   copy to d1 with a bad spot', brief(r)); r = copy(src, d2, log); say('   copy to d2 (no bad spot any more)', brief(r)); r = copy(src, d1, log); say('   copy to d1 again', brief(r), 'd1 right:', rd(d1 + '/clip.mov') == g); v = verify(d1, log, True); say('   verify --fresh d1 rc', v.rc, v.out.strip())
if on('23'):
    say('== R23 log folder inside DEST; the source has an older rescue with the same folder name'); W = place('r23'); src, dst = W + '/src', W + '/dst'; log = dst + '/log'; wr(src + '/a.mov', rnd.randbytes(100_000))
    wr(src + '/log/copy.manifest.tsv', b'status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\tdst_mtime\tbad_bytes\nOK\t5\t1\t1\t1\t-\told.mov\told.mov\t1.000\t0\n'); wr(src + '/z.mov', rnd.randbytes(100_000))
    r = copy(src, dst, log); say('   copy', brief(r), tree(dst)); say('   manifest now', manifest(log)); v = verify(dst, log, True); say('   verify --fresh rc', v.rc, v.out.strip(), v.err.strip())
    with open(dst + '/a.mov', 'r+b') as f: f.write(b'xx')
    v = verify(dst, log, True); say('   a.mov damaged in the copy; verify --fresh rc', v.rc, v.out.strip()); r = copy(src, dst, log); say('   copy again', brief(r))
    W = place('r23b'); src, dst = W + '/src', W + '/dst'; log = dst + '/log'; wr(src + '/a.mov', rnd.randbytes(100_000)); z = wr(src + '/z.mov', rnd.randbytes(100_000))
    wr(src + '/log/copy.manifest.tsv', ('status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\tdst_mtime\tbad_bytes\nOK\t100000\t1700000000\t1700000000\t1\t%s\tz.mov\tz.mov\t1700000000.000\t0\n' % h(z)).encode()); r = copy(src, dst, log); say('   older list on the source names only z.mov: copy --verify', brief(r))
    with open(dst + '/a.mov', 'r+b') as f: f.write(b'xx')
    v = verify(dst, log, True); say('   a.mov damaged in the copy; verify --fresh rc', v.rc, v.out.strip())
    W = place('r23c'); src, dst = W + '/src', W + '/dst'; log = dst + '/log'; wr(src + '/a.mov', rnd.randbytes(100_000)); r = copy(src, dst, log); say('   control: log inside DEST, nothing of that name on the source', brief(r))
say('done')
