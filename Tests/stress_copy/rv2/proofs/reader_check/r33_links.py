import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
LIB = BASE + '/lib/libfx2.dylib'
P = lambda log: [x for x in problems(log) if x[0] != 'same_disk']
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    W = newdir('r33', base); R = random.Random(33); src, dst, log = W + '/src', W + '/dst', W + '/log'
    put(src, 'a.txt', b'a' * 50); put(src, 'b.txt', b'b' * 50); put(src, 'D/x.txt', b'x'); put(src, 'E/y.txt', b'y')
    for n, t in (('l1', 'a.txt'), ('l2', 'a.txt'), ('l3', 'D'), ('l4', 'a.txt'), ('l5', '/nowhere/at all'), ('l6', 'a.txt'), ('l7', 'ü/é 文.txt')): os.symlink(t, src + '/' + n)
    show = lambda: {n: os.readlink(dst + '/' + n) if os.path.islink(dst + '/' + n) else 'folder' if os.path.isdir(dst + '/' + n) else repr(get(dst + '/' + n)[:8]) if os.path.exists(dst + '/' + n) else '-' for n in sorted(os.listdir(dst))}
    r = run(copy_args(src, dst, log)); print(fs, 'copy 1:', brief(r), P(log), compare(src, dst), '\n    ', show())
    aw = lambda n: os.rename(src + '/' + n, W + '/away_' + n)
    aw('l1'); os.symlink('b.txt', src + '/l1')                 # same length, other target
    aw('l2'); os.symlink('E/y.txt', src + '/l2')               # other length
    aw('l3'); os.symlink('E', src + '/l3')                     # to another folder
    aw('l4'); put(src, 'l4', b'now a file')                    # link -> file
    aw('b.txt'); os.symlink('a.txt', src + '/b.txt')           # file -> link
    aw('l6'); put(src, 'l6/in.txt', b'now a folder')           # link -> folder
    aw('E'); os.symlink('D', src + '/E')                       # folder -> link to a folder
    os.rename(dst + '/l5', W + '/l5 of the copy'); put(dst, 'l5', b'mine')   # the person puts a file in the place of a link in the copy
    for k in (2, 3):
        r = run(copy_args(src, dst, log)); print(fs, 'copy %d:' % k, brief(r), '\n     ', P(log), '\n     differences', compare(src, dst), '\n    ', show())
