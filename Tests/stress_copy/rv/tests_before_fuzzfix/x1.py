import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
rnd = random.Random(201); which = sys.argv[1:]
def on(x): return not which or x in which
def clean(p): return [x for x in p if 'same_disk' not in x]
def new(tag): W = place(tag); return W, W + '/src', W + '/dst', W + '/log'
if on('a'):
    say('== a. file emptied on the source (EMPTY_NOW, the only copy is in DEST); the copy is then lost or damaged'); W, src, dst, log = new('xa'); g = wr(src + '/clip.mov', rnd.randbytes(50_000)); wr(src + '/b.txt', b'b'); wr(dst + '/clip.mov', g); wr(src + '/clip.mov', b'', 1700001000)
    r = copy(src, dst, log); say('   copy (the person had a full clip.mov in DEST, the source has an empty one)', brief(r), clean(problems(log)), [l[:12] for l in manifest(log)]); open(dst + '/clip.mov', 'r+b').write(b'XXXX'); v = verify(dst, log, True); say('   kept copy damaged: verify --fresh rc', v.rc, v.out.strip()); os.rename(dst + '/clip.mov', W + '/away'); v = verify(dst, log, True); say('   kept copy deleted: verify --fresh rc', v.rc, v.out.strip())
    W, src, dst, log = new('xa2'); g = wr(src + '/clip.mov', rnd.randbytes(50_000)); wr(src + '/b.txt', b'b'); r = copy(src, dst, log); wr(src + '/clip.mov', b'', 1700001000); r = copy(src, dst, log); say('   copied first, emptied on the source later', brief(r), [l[:12] for l in manifest(log)]); os.rename(dst + '/clip.mov', W + '/away'); v = verify(dst, log, True); say('   kept copy deleted: verify --fresh rc', v.rc, v.out.strip().replace('\n', ' | '))
if on('b'):
    say('== b. a verified copy, then one run in which lstat fails, then the file is not listed any more: is the copy still checked?'); W, src, dst, log = new('xb'); [wr(src + '/D/f%d.mov' % i, rnd.randbytes(5000)) for i in range(3)]; copy(src, dst, log); copy(src, dst, log, 'lstat|p=/src/D/f1.mov|err=5'); os.rename(src + '/D/f1.mov', W + '/gone'); r = copy(src, dst, log); say('   run 3', brief(r), clean(problems(log)), [l[:5] + l.split('\t')[6] for l in manifest(log)]); open(dst + '/D/f1.mov', 'r+b').write(b'XXXX'); v = verify(dst, log, True); say('   the good copy f1.mov is damaged now: verify --fresh rc', v.rc, v.out.strip())
if on('c'):
    say('== c. destination without time zones in its dates (FAT32): after a change of time zone all dates there are an hour off')
    for ver in (True, False):
        W, src, dst, log = new('xc'); [wr(src + '/D/f%d.mov' % i, rnd.randbytes(5000)) for i in range(4)]; copy(src, dst, log, verify=ver)
        for a, _, fs in os.walk(dst):
            for f in fs: s = os.stat(os.path.join(a, f)); os.utime(os.path.join(a, f), (s.st_mtime + 3600, s.st_mtime + 3600))
        r = copy(src, dst, log, verify=False); say('   %s before: next copy' % ('verified' if ver else 'not verified'), brief(r), clean(problems(log))[:2], len(tree(dst)), 'files in the copy of 4')
if on('d'):
    say('== d. two disks without mount (images) into one log folder of extract'); T = place('xd', True); 
    for k in (1, 2): v = Vol('%s/%d.img' % (T, k)); v.root(v.file('C0001.MOV', bytes([k]) * 40_000), v.file('only%d.mov' % k, bytes([k]) * 1000)); v.done()
    for k in (1, 2): r = go(['extract', '%s/%d.img' % (T, k), T + '/out', '--log', T + '/log', '--path', 'C0001.MOV', '--path', 'only%d.mov' % k]); say('   image', k, 'rc', r.rc, r.out.strip().split('\n')[-1], {f: rd(T + '/out/' + f)[:1] for f in sorted(os.listdir(T + '/out'))}, problems(T + '/log', 'extract'))
if on('e'):
    say('== e. check: the report cannot be written'); T = place('xe', True); v = Vol(T + '/a.img'); v.root(v.file('a.mov', b'a' * 1000)); v.done(); os.makedirs(T + '/ro'); os.chmod(T + '/ro', 0o555); r = go(['check', T + '/a.img', '--json', T + '/ro/r.json', '--md', T + '/ro/r.md']); say('   --json and --md into a folder that cannot be written: rc', r.rc, r.out.strip().split('\n')[-2:], r.err.strip()[-200:]); os.chmod(T + '/ro', 0o755); r = go(['check', T + '/a.img', '--json', T + '/none/x/r.json']); say('   --json into a folder that does not exist: rc', r.rc, r.err.strip()[-120:], os.path.exists(T + '/none'))
if on('f'):
    say('== f. the source is empty for one run (disk mounted, top folder shows nothing), everything was copied before'); W, src, dst, log = new('xf'); [wr(src + '/D/f%d.mov' % i, rnd.randbytes(5000)) for i in range(3)]; copy(src, dst, log); r = copy(src, dst, log, 'readdir|end=/src|eof=1'); say('   run 2', brief(r), clean(problems(log)), result(log))
    W, src, dst, log = new('xf2'); [wr(src + '/D/f%d.mov' % i, rnd.randbytes(5000)) for i in range(3)]; wr(src + '/E/g.mov', b'g'); copy(src, dst, log); r = copy(src, dst, log, 'readdir|end=/src/D|eof=1'); say('   only folder D shows nothing', brief(r), clean(problems(log)))
    W, src, dst, log = new('xf3'); [wr(src + '/D/f%d.mov' % i, rnd.randbytes(5000)) for i in range(3)]; wr(src + '/E/g.mov', b'g'); r = copy(src, dst, log, 'readdir|end=/src/D|eof=1'); say('   first copy ever, folder D shows nothing although it has files (Mac cannot know)', brief(r), clean(problems(log)))
if on('g'):
    say('== g. changed_in_copy: the changed file is never checked again, also when it is broken later'); W, src, dst, log = new('xg'); wr(src + '/doc.txt', b'version 1'); wr(src + '/b', b'b'); copy(src, dst, log); wr(dst + '/doc.txt', b'my own longer version', None); r = copy(src, dst, log); say('   run 2', brief(r), clean(problems(log))); v = verify(dst, log, True); say('   verify --fresh rc', v.rc, v.out.strip().replace('\n', ' | ')); r = copy(src, dst, log); say('   the copy after that --fresh', brief(r), clean(problems(log)), tree(dst), rd(dst + '/doc.txt'))
say('done')
