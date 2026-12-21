import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
rnd = random.Random(119); which = sys.argv[1:]
def on(x): return not which or x in which
def clean(p): return [x for x in p if 'same_disk' not in x]
def mount(W, fs='HFS+', mb=40, name='RC'):
    M = W + '/m'; os.makedirs(M, exist_ok=True); subprocess.run(['hdiutil', 'create', '-quiet', '-size', '%dm' % mb, '-fs', fs, '-volname', name, W + '/s.dmg'], check=True)
    return M, subprocess.run(['hdiutil', 'attach', '-nobrowse', '-mountpoint', M, W + '/s.dmg'], capture_output=True, text=True, check=True).stdout.split()[0]
def off(dev): say('  ', subprocess.run(['hdiutil', 'detach', dev], capture_output=True, text=True).stdout.strip())
if on('19'):
    say('== R19 two copies at once into one folder, two log folders'); W = place('r19'); dst = W + '/dst'; g = {}
    for k in (1, 2):
        for n, size in (('C0001.MP4', 20 << 20), ('BIG.MP4', 80 << 20)): g[k, n] = h(wr('%s/card%d/%s' % (W, k, n), bytes([k]) * size))
    ps = [start(['copy', '%s/card%d' % (W, k), dst, '--log', '%s/log%d' % (W, k), '--speed', 'full', '--verify', '--progress-json'], ['pread|p=/card%d/|ms=%d' % (k, 40 if k == 1 else 70)]) for k in (1, 2)]
    outs = [p.communicate()[0].decode() for p in ps]
    for k, p in enumerate(ps, 1): say('   card %d: rc' % k, p.returncode, clean(problems('%s/log%d' % (W, k))), [l[:60] for l in manifest('%s/log%d' % (W, k))])
    for f in sorted(os.listdir(dst)): d = rd(dst + '/' + f); say('   %-40s %d bytes:' % (f, len(d)), [kn for kn, x in g.items() if x == h(d)] or {v: d[::4096].count(v) for v in set(d[::4096])})
    for k in (1, 2): v = verify(dst, '%s/log%d' % (W, k), True); say('   verify --fresh with log %d: rc' % k, v.rc, v.out.strip().replace('\n', ' | '))
    # small files only, the normal case of two cards copied at once
    W = place('r19b'); dst = W + '/dst'; g = {}
    for k in (1, 2):
        for i in range(60): g[k, i] = h(wr('%s/card%d/DCIM/C%04d.MP4' % (W, k, i), bytes([k, i]) * 20000))
    ps = [start(['copy', '%s/card%d' % (W, k), dst, '--log', '%s/log%d' % (W, k), '--speed', 'full', '--verify', '--progress-json'], ['pread|p=/card%d/|ms=5' % k]) for k in (1, 2)]; [p.communicate() for p in ps]
    have = {h(os.path.join(a, f)) for a, _, fs in os.walk(dst) for f in fs}; say('   60 + 60 small files of the same names: rc', [p.returncode for p in ps], 'files in the copy', len(tree(dst)), '| contents lost: card 1', sum(g[1, i] not in have for i in range(60)), 'card 2', sum(g[2, i] not in have for i in range(60)), '| notes', [len(clean(problems('%s/log%d' % (W, k)))) for k in (1, 2)])
if on('21'):
    say('== R21 two entries of one name in a folder'); W = place('r21'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/DCIM/C0001.MP4', rnd.randbytes(300_000)); wr(src + '/DCIM/C0002.MP4', rnd.randbytes(1000)); e = dict(TWIN_DIR='/src/DCIM', TWIN_NAME='C0001.MP4')
    for k in (1, 2): r = copy(src, dst, log, lib=C + '/lib/libtwin.dylib', env=e); say('   run', k, brief(r), clean(problems(log)), [(f, os.path.getsize(dst + '/DCIM/' + f), h(dst + '/DCIM/' + f)[:8]) for f in sorted(os.listdir(dst + '/DCIM'))])
    say('   -- extract --copied with an image whose folder has two files of one name and size'); T = place('r21', True); v = Vol(T + '/a.img'); one, two = rnd.randbytes(300_000), rnd.randbytes(300_000); v.root(v.folder('DCIM', v.file('C0001.MP4', one) + v.file('C0001.MP4', two) + v.file('C0002.MP4', b'x' * 1000))); v.done()
    src, dst, log = T + '/src', T + '/dst', T + '/log'; wr(src + '/DCIM/C0001.MP4', one); wr(src + '/DCIM/C0002.MP4', b'x' * 1000); r = copy(src, dst, log); s = json.loads(rd(log + '/copy.source.json')); s['folder'] = '.'; s.pop('uuid', None); json.dump(s, open(log + '/copy.source.json', 'w'))
    c = go(['check', T + '/a.img']); say('   check rc', c.rc, c.out.split('\n')[0]); x = go(['extract', T + '/a.img', T + '/out', '--log', T + '/xlog', '--copied', log + '/copy.manifest.tsv']); say('   extract --copied rc', x.rc, x.out.strip().split('\n')[-1], '| second file anywhere:', any(h(os.path.join(a, f)) == h(two) for d in (dst, T + '/out') for a, _, fs in os.walk(d) for f in fs))
    x = go(['extract', T + '/a.img', T + '/out2', '--log', T + '/xlog2', '--path', 'DCIM']); say('   (extract --path DCIM gives both: rc', x.rc, tree(T + '/out2'), ')')
if on('22'):
    say('== R22 case-sensitive source with A.dat and a.dat'); W = place('r22', True); M, dev = mount(W, 'Case-sensitive HFS+'); T = place('r22')
    try:
        for tag, gone in (('later A.dat is deleted on the source', True),):
            dst, log = T + '/dst', T + '/log'; wr(M + '/Shoot/A.dat', b'CAPITAL.' * 4096); wr(M + '/Shoot/a.dat', b'small...' * 4096); r = copy(M, dst, log); say('   1st copy', brief(r), clean(problems(log)), [(f, rd(dst + '/Shoot/' + f)[:8]) for f in sorted(os.listdir(dst + '/Shoot'))])
            shutil.move(M + '/Shoot/A.dat', T + '/A_away.dat'); r = copy(M, dst, log); say('   2nd copy,', tag, brief(r), clean(problems(log)), [(f, rd(dst + '/Shoot/' + f)[:8]) for f in sorted(os.listdir(dst + '/Shoot'))]); have = {h(dst + '/Shoot/' + f) for f in os.listdir(dst + '/Shoot')}; say('   content of A.dat still in the copy:', h(b'CAPITAL.' * 4096) in have)
        # the same with other dates and sizes: A.dat's copy is then recognised as foreign?
        dst, log = T + '/dst2', T + '/log2'; wr(M + '/S2/A.dat', b'CAPITAL.' * 5000, 1700000500); wr(M + '/S2/a.dat', b'small...' * 4096); r = copy(M + '/S2', dst, log); shutil.move(M + '/S2/A.dat', T + '/A2_away.dat'); r = copy(M + '/S2', dst, log); say('   other size and date: 2nd copy', brief(r), clean(problems(log)), [(f, rd(dst + '/' + f)[:8]) for f in sorted(os.listdir(dst))])
    finally: off(dev)
if on('24'):
    say('== R24 attributes that cannot be read'); W = place('r24'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/Old Font', b'', None); open(src + '/Old Font/..namedfork/rsrc', 'wb').write(rnd.randbytes(200_000)); wr(src + '/clip.mov', b'c' * 1000); subprocess.run(['xattr', '-w', 'com.apple.metadata:_kMDItemUserTags', 'red', src + '/clip.mov'])
    r = copy(src, dst, log, 'getxattr|err=5'); rf = lambda: os.path.getsize(dst + '/Old Font/..namedfork/rsrc') if os.path.exists(dst + '/Old Font/..namedfork/rsrc') else 0; say('   EIO on all attributes', brief(r), clean(problems(log)), '| resource fork in the copy', rf()); r = copy(src, dst, log); say('   2nd run without the fault', brief(r), clean(problems(log)), '| resource fork', rf(), '| tags', subprocess.run(['xattr', dst + '/clip.mov'], capture_output=True, text=True).stdout.split())
if on('25'):
    say('== R25 DEST = the folder that holds SOURCE'); W = place('r25'); X = W + '/disk'; wr(X + '/Card/Card/C0001.MOV', b'take 1' * 1000); wr(X + '/Card/C0001.MOV', b'top file' * 1000); wr(X + '/mine.txt', b'mine'); was = tree(X + '/Card'); r = copy(X + '/Card', X, W + '/log'); say('   copy X/Card -> X', brief(r), clean(problems(W + '/log'))); say('   source before', was, '\n   source after ', tree(X + '/Card'))
    r = copy(X + '/Card', X + '/Card_copy', X + '/log2'); say('   DEST and LOG beside SOURCE on the same volume', brief(r), problems(X + '/log2'))
if on('26'):
    say('== R26 link in the copy pointed elsewhere by the person'); W = place('r26'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/a.txt', b'a'); os.symlink('a.txt', src + '/link'); r = copy(src, dst, log); os.rename(dst + '/link', W + '/old_link'); os.symlink('my/own/place', dst + '/link'); r = copy(src, dst, log); say('   run 2', brief(r), clean(problems(log)), sorted(os.listdir(dst)), '->', os.readlink(dst + '/link'), [l[20:] for l in logtext(log) if 'link' in l.lower() and 'START' not in l and 'FINISHED' not in l])
    v = None; W = place('r26b'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/a.txt', b'a'); os.symlink('a.txt', src + '/link'); r = copy(src, dst, log); os.rename(dst + '/link', W + '/old_link'); wr(dst + '/link', b'a real file of mine'); r = copy(src, dst, log); say('   a real file in place of the link: run 2', brief(r), clean(problems(log)), tree(dst))
if on('27'):
    say('== R27 names 1...999 are used up'); W = place('r27'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/a.txt', b'from the source'); wr(dst + '/a.txt', b'mine, number 1000'); [wr(dst + '/a (原来就在这里的 %d).txt' % k, b'mine, number %d' % k) for k in range(1, 1000)]
    r = copy(src, dst, log); say('   copy', brief(r), clean(problems(log))); have = {rd(dst + '/' + f) for f in os.listdir(dst)}; say('   lost:', [k for k in range(1, 1001) if b'mine, number %d' % k not in have])
say('done')
