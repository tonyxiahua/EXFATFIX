import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
rnd = random.Random(148); which = sys.argv[1:]
def on(x): return not which or x in which
def clean(p): return [x for x in p if 'same_disk' not in x]
if on('48'):
    say('== R48 a large DAMAGED file, little free space on the destination'); W = place('r48', True); M = W + '/m'; os.makedirs(M); subprocess.run(['hdiutil', 'create', '-quiet', '-size', '70m', '-fs', 'HFS+', '-volname', 'RC48', W + '/s.dmg'], check=True)
    dev = subprocess.run(['hdiutil', 'attach', '-nobrowse', '-mountpoint', M, W + '/s.dmg'], capture_output=True, text=True, check=True).stdout.split()[0]
    try:
        T = place('r48'); src, dst, log = T + '/src', M + '/dst', T + '/log'; wr(src + '/A/big.mov', rnd.randbytes(40 << 20)); wr(src + '/B/one.txt', b'one'); bad = 'pread|p=/src/A/big.mov|a=%d|b=%d|err=5' % (20 << 20, (20 << 20) + 4096)
        r = copy(src, dst, log, bad, verify=False); say('   1st copy', brief(r), clean(problems(log)), 'free %d MB' % (os.statvfs(M).f_bavail * os.statvfs(M).f_frsize >> 20)); wr(src + '/B/new.txt', b'new')
        for k in (2, 3): r = copy(src, dst, log, bad, verify=False); say('   copy', k, brief(r), [l[20:150] for l in logtext(log) if 'FATAL' in l][-1:], '| B/new.txt in the copy:', os.path.exists(dst + '/B/new.txt'), '| damaged copy still there:', os.path.exists(dst + '/A/big.mov'))
    finally: say('  ', subprocess.run(['hdiutil', 'detach', dev], capture_output=True, text=True).stdout.strip())
if on('49'):
    say('== R49 a folder beyond the line whose place in the Mac view is the top folder'); W = place('r49'); T = place('r49', True); CS = 256 << 10; v = Vol(T + '/a.img', size=2 ** 44 + (64 << 30), cs=CS); H = v.rootc + 2 ** 44 // CS; v.free = 400; v.take(1, H); a, b = rnd.randbytes(50_000), rnd.randbytes(60_000)
    say('   folder at cluster', H, 'first beyond the line is', v.line(), '-> Mac view', v.mac(H), 'root', v.rootc); v.root(v.file('a.mov', a), v.folder('DCIM', v.file('b.mov', b)), ent('New folder', cluster=H, size=CS, folder=True)); v.done()
    c = go(['check', T + '/a.img', '--json', W + '/a.json']); j = json.loads(rd(W + '/a.json')); say('   check rc', c.rc, j['verdict']['title'], '| wrap', [(f['dirPath'], f['verdict'], f['ownerPath']) for f in j['wrapFindings']], '| macOnly', [(m['path'], m['status']) for m in j['macOnly']], '| skip', j['skipForCopy'], '| walk', [(p['kind'], p['path']) for p in j['walkProblems']])
    src = W + '/src'; wr(src + '/a.mov', a); wr(src + '/DCIM/b.mov', b); os.makedirs(src + '/New folder'); e = dict(INSIDE_TOP=src, INSIDE_NAME='New folder'); L = C + '/lib/libinside.dylib'
    r = copy(src, W + '/dst', W + '/log', lib=L, env=e); t = tree(W + '/dst'); say('   copy without a report', brief(r), '| %d files, %d bytes from 110 000' % (len(t), sum(int(x.rsplit('(', 1)[1][:-1]) for x in t)), clean(problems(W + '/log'))[:3])
    rec = json.loads(rd(W + '/log/copy.source.json')); top = rec['folder'] + '/'; j['volumeUUID'] = rec['uuid']
    for k in ('skipForCopy', 'partlyOverwritten', 'doubtful'): j[k] = [top + p for p in j[k]]
    json.dump(j, open(W + '/report.json', 'w')); r = copy(src, W + '/dst2', W + '/log2', lib=L, env=e, extra=['--report', W + '/report.json']); t = tree(W + '/dst2'); say('   copy with the report', brief(r), '| %d files, %d bytes' % (len(t), sum(int(x.rsplit('(', 1)[1][:-1]) for x in t)), 'skippedOverwritten', r.copied['skippedOverwritten'], clean(problems(W + '/log2'))[:3])
if on('53'):
    say('== R53 a list line torn inside the path'); W = place('r53'); src, dst, log = W + '/src', W + '/dst', W + '/log'; [wr(src + '/Folder/clip_%d.mov' % i, rnd.randbytes(5000)) for i in range(4)]; copy(src, dst, log, verify=False); m = rd(log + '/copy.manifest.tsv').split(b'\n')[:-1]; l = m[-1]; p = l.index(b'Folder/', l.index(b'Folder/') + 3)
    for cut in (p + 12, p + 3, p - 6, l.index(b'Folder/') + 9):
        L2 = W + '/log_%d' % cut; os.makedirs(L2); shutil.copy(log + '/copy.source.json', L2); open(L2 + '/copy.manifest.tsv', 'wb').write(b'\n'.join(m[:-1]) + b'\n' + l[:cut]); rs = [copy(src, dst, L2) for _ in range(3)]; say('   cut after ...%r:' % l[:cut][-22:].decode(), ' | '.join('run %d rc %d %s' % (i + 1, r.rc, {k: r.verified[k] for k in ('ok', 'missing', 'notCopied') if r.verified and r.verified[k]}) for i, r in enumerate(rs)), '| verify --fresh rc', verify(dst, L2, True).rc, verify(dst, L2, True).out.split('\n')[0])
if on('54'):
    say('== R54 a file is replaced by a folder of the same name; a name changes only in case'); W = place('r54'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/x', b'a file'); wr(src + '/z', b'z'); copy(src, dst, log); os.rename(src + '/x', W + '/old'); wr(src + '/x/new.mov', b'now a folder')
    for k in (2, 3): r = copy(src, dst, log); say('   run', k, brief(r), clean(problems(log)), tree(dst))
    v = verify(dst, log, True); say('   verify --fresh rc', v.rc, v.out.strip().replace('\n', ' | '))
    W = place('r54b'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/S/Clip.mov', rnd.randbytes(3000)); copy(src, dst, log); os.rename(src + '/S/Clip.mov', src + '/S/tmp'); os.rename(src + '/S/tmp', src + '/S/clip.mov'); new = wr(src + '/S/clip.mov', rnd.randbytes(3100), 1700005000)
    for k in (2, 3): r = copy(src, dst, log); say('   Clip.mov -> clip.mov and edited: run', k, brief(r), clean(problems(log)), tree(dst))
    v = verify(dst, log, True); say('   verify --fresh rc', v.rc, v.out.strip().replace('\n', ' | '), '| new content in the copy', any(h(dst + '/S/' + f) == h(new) for f in os.listdir(dst + '/S')))
    W = place('r54c'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/S/Clip.mov', rnd.randbytes(3000)); copy(src, dst, log); os.rename(src + '/S/Clip.mov', src + '/S/tmp'); os.rename(src + '/S/tmp', src + '/S/clip.mov'); r = copy(src, dst, log); say('   only renamed in case: run 2', brief(r), clean(problems(log)), tree(dst)); r = copy(src, dst, log); v = verify(dst, log, True); say('   run 3', brief(r), 'verify --fresh rc', v.rc)
if on('55'):
    say('== R55 a verified copy; later lstat of the source file fails'); W = place('r55'); src, dst, log = W + '/src', W + '/dst', W + '/log'; [wr(src + '/f%d.mov' % i, rnd.randbytes(5000)) for i in range(3)]; copy(src, dst, log)
    r = copy(src, dst, log, 'lstat|p=/src/f1.mov|err=5'); say('   lstat EIO', brief(r), clean(problems(log)), '| copy right', rd(dst + '/f1.mov') == rd(src + '/f1.mov')); v = verify(dst, log, True); say('   verify --fresh rc', v.rc, v.out.strip().replace('\n', ' | ')); r = copy(src, dst, log); say('   source fine again', brief(r))
    W = place('r55b'); src, dst, log = W + '/src', W + '/dst', W + '/log'; [wr(src + '/D/f%d.mov' % i, rnd.randbytes(5000)) for i in range(3)]; copy(src, dst, log); r = copy(src, dst, log, 'opendir|end=/src/D|err=5'); say('   for comparison: the folder cannot be listed any more', brief(r), clean(problems(log)))
    W = place('r55c'); src, dst, log = W + '/src', W + '/dst', W + '/log'; [wr(src + '/D/f%d.mov' % i, rnd.randbytes(5000)) for i in range(3)]; copy(src, dst, log); r = copy(src, dst, log, 'pread|p=/src/D/f1|err=5'); say('   for comparison: its content cannot be read any more', brief(r), clean(problems(log)))
if on('59'):
    say('== R59 an item called like the Trash folder of the copy'); W = place('r59'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/.Trashes/501/a.mov', b'trash'); wr(src + '/原盘废纸篓里的文件', b'a file of that name')
    for k in (1, 2, 3): r = copy(src, dst, log); say('   file: run', k, brief(r), clean(problems(log)), tree(dst))
    W = place('r59b'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/.Trashes/501/same.mov', b'trash'); wr(src + '/原盘废纸篓里的文件/501/same.mov', b'folder'); 
    for k in (1, 2, 3): r = copy(src, dst, log); say('   folder: run', k, brief(r), clean(problems(log)), tree(dst))
if on('60'):
    say('== R60 close() of a small file reports an error'); W = place('r60'); src, dst, log = W + '/src', W + '/dst', W + '/log'; [wr(src + '/f%d.mov' % i, rnd.randbytes(5000)) for i in range(3)]; r = copy(src, dst, log, 'close|p=/dst/f1.mov|err=5', verify=False); say('   copy', brief(r), clean(problems(log)), [l[:20] for l in manifest(log)], errors(log))
if on('61'):
    say('== R61 listing of a folder breaks off after some names'); 
    for tag, mx in (('always', ''), ('once', '|max=1')): W = place('r61'); src, dst, log = W + '/src', W + '/dst', W + '/log'; [wr(src + '/D/f%02d.mov' % i, rnd.randbytes(500)) for i in range(20)]; r = copy(src, dst, log, 'readdir|end=/src/D|skip=12|err=5' + mx); say('   %s:' % tag, brief(r), clean(problems(log)), len(tree(dst)), 'of 20 files')
say('done')
