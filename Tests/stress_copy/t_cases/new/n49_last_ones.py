import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
P = lambda: [p for p in problems(log) if p[0] != 'same_disk']
want = sys.argv[1:]
def part(n): return not want or n in want
if part('sizes'):
    print('--- sizes around every border, each file with its last 4 KiB unreadable the first time (all copied as DAMAGED), then everything readable')
    W = newdir('n49'); R = random.Random(49); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
    S = [0, 1, 4095, 4096, 4097, 262143, 262144, 262145, 8 * MB - 1, 8 * MB, 8 * MB + 1, 32 * MB - 1, 32 * MB, 32 * MB + 1, 40 * MB - 4096, 40 * MB, 40 * MB + 1]
    for s in S: put(src, 'f%09d.mov' % s, R.randbytes(s))
    r = run(copy_args(src, dst, log)); print('   no fault:', brief(r), 'as the source:', compare(src, dst) == [])
    W = newdir('n49'); dst, log = W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
    rules = ';'.join('op=pread,path=/src/f%09d.mov,from=%d,to=%d,err=5' % (s, (s - 1) // 4096 * 4096, s) for s in S if s)
    r = run(copy_args(src, dst, log), env_for(rules, None, roots), timeout=600); b = [x for x in compare(src, dst)]; print('   last block bad:', brief(r), '%.0f s' % r.secs); bad = 0
    for s in S:
        a = get(src + '/f%09d.mov' % s); c = get(dst + '/f%09d.mov' % s) if os.path.exists(dst + '/f%09d.mov' % s) else None; k = (s - 1) // 4096 * 4096 if s else 0
        if c is None or len(c) != s or c[:k] != a[:k] or c[k:] != bytes(s - k): bad += 1; print('      NOT AS EXPECTED', s, None if c is None else len(c))
    print('   copies with anything else wrong than the last block: %d; problems: %d (files with a bad block: %d)' % (bad, len(P()), len(S) - 1)); r = run(copy_args(src, dst, log)); print('   readable again:', brief(r), 'as the source:', compare(src, dst) == [], '| extra files:', sorted(set(tree(dst)) - set(tree(src))))
if part('tags'):
    print('--- two copies at the same time into one DEST with the same --log but another --tag')
    W = newdir('n49t'); src, dst, log = W + '/src', W + '/dst', W + '/log'; A, B2 = W + '/card1', W + '/card2'; R = random.Random(5)
    a, b = R.randbytes(64 * MB), R.randbytes(64 * MB); put(A, 'DCIM/C0001.MP4', a); put(B2, 'DCIM/C0001.MP4', b); t = time.time()
    p1 = start(['copy', A, dst, '--log', log, '--tag', 'one', '--speed', 'full', '--progress-json']); p2 = start(['copy', A if False else B2, dst, '--log', log, '--tag', 'two', '--speed', 'full', '--progress-json']); r1, r2 = finish(p1, t, 60), finish(p2, t, 60)
    print('   one: rc=%d %s' % (r1.rc, brief(r1))); print('   two: rc=%d %s %s' % (r2.rc, brief(r2), [m[:200] for m in r2.logs()][-1:]))
    for f in sorted(tree(dst)): h = sha(dst + '/' + f); print('   ', f, 'card 1' if h == hashlib.sha256(a).hexdigest() else 'card 2' if h == hashlib.sha256(b).hexdigest() else 'NEITHER')
if part('links'):
    print('--- does verify look at links and folders?')
    W = newdir('n49l'); src, dst, log = W + '/src', W + '/dst', W + '/log'; put(src, 'Reel/a.mov', b'a' * 5000); put(src, 'Reel/b.mov', b'b' * 5000)
    for n, t in (('l1', 'Reel/a.mov'), ('l2', '/Volumes/Old/x'), ('l3', 'Reel')): os.symlink(t, src + '/' + n)
    os.makedirs(src + '/Empty folder/Sub'); r = run(copy_args(src, dst, log)); print('   copy:', brief(r))
    os.unlink(dst + '/l1'); os.symlink('Reel/b.mov', dst + '/l1'); r = run(['verify', dst, '--log', log, '--fresh']); print('   l1 points to another file   : verify --fresh rc=%d %s' % (r.rc, r.out.strip().replace('\n', ' | ')))
    os.unlink(dst + '/l1'); os.symlink('Reel/a.mov', dst + '/l1'); os.rename(dst + '/l2', W + '/l2'); r = run(['verify', dst, '--log', log, '--fresh']); print('   l2 gone                     : verify --fresh rc=%d %s' % (r.rc, r.out.strip().replace('\n', ' | ')))
    os.rename(W + '/l2', dst + '/l2'); os.rename(dst + '/Empty folder', W + '/Empty folder'); r = run(['verify', dst, '--log', log, '--fresh']); print('   folder "Empty folder" gone  : verify --fresh rc=%d %s' % (r.rc, r.out.strip().replace('\n', ' | '))); r = run(copy_args(src, dst, log)); print('      copy again:', brief(r), P(), 'folder there:', os.path.isdir(dst + '/Empty folder/Sub'))
if part('xattr'):
    print('--- a resource fork of 60 MB and 300 attributes on one file')
    W = newdir('n49x', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'; R = random.Random(6); p = put(src, 'Old project', b'x' * 100, None); rf = R.randbytes(60 * MB)
    with open(p + '/..namedfork/rsrc', 'wb') as f: f.write(rf)
    for i in range(300): setx(p, 'user.mark.%03d' % i, R.randbytes(100))
    os.utime(p, (1_700_000_000, 1_700_000_000)); r = run(copy_args(src, dst, log)); a, b = xattrs(src + '/Old project'), xattrs(dst + '/Old project'); print('   ', brief(r), P(), 'attributes in the source %d, in the copy %d, equal: %s; resource fork %d bytes' % (len(a), len(b), a == b, len(b.get('com.apple.ResourceFork', b''))))
if part('linkdir'):
    print('--- the folder "Reel" of the copy was moved elsewhere and a link left in its place')
    W = newdir('n49d', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'; put(src, 'Reel/a.mov', b'a' * 5000); put(src, 'Reel/b.mov', b'b' * 5000); r = run(copy_args(src, dst, log)); os.makedirs(W + '/other disk'); os.rename(dst + '/Reel', W + '/other disk/Reel'); os.symlink(W + '/other disk/Reel', dst + '/Reel'); put(src, 'Reel/c.mov', b'c' * 5000)
    r = run(copy_args(src, dst, log)); print('   copy again:', brief(r), P()); print('   in the copy:', sorted(tree(dst)), '| Reel is a link:', os.path.islink(dst + '/Reel'), '| elsewhere:', sorted(tree(W + '/other disk')))
