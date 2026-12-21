import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# Files that may only be read (permissions 0444) on an APFS / HFS+ source disk
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
def show(dst, f):
    p = dst + '/' + f; s = os.lstat(p); return '%s %o flags %x attrs %s' % (f, s.st_mode & 0o777, s.st_flags, {k: len(v) for k, v in xattrs(p).items()})
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    print('=====', fs)
    W = newdir('r04', base); R = random.Random(4); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
    p = put(src, 'bad.mov', R.randbytes(300_000)); os.chmod(p, 0o444); put(src, 'ok.mov', R.randbytes(1000))
    fx = 'op=pread,path=/src/bad.mov,from=100000,to=104000,err=5'
    r = run(copy_args(src, dst, log), env_for(fx, None, roots)); print('--- a 0444 file with a bad spot on the source, first copy:', brief(r)); print('     ', P(log)); print('      manifest:', [(m[0], m[6]) for m in manifest(log)], '| in the copy:', [(f, os.stat(dst + '/' + f).st_size) for f in tree(dst)])
    r = run(copy_args(src, dst, log), env_for(fx, None, roots)); print('    second copy:', brief(r)); print('     ', P(log))
    W = newdir('r04', base); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
    p = put(src, 'bad.mov', R.randbytes(300_000)); put(src, 'ok.mov', R.randbytes(1000))
    r = run(copy_args(src, dst, log), env_for(fx, None, roots)); print('--- control, the same file with 0644:', brief(r)); print('     ', P(log))
    W = newdir('r04', base); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
    p = put(src, 'Garamond', R.randbytes(1000)); setx(p, 'com.apple.ResourceFork', R.randbytes(2000)); setx(p, 'com.apple.FinderInfo', b'FFILDMOV' + bytes(24)); os.chmod(p, 0o444)
    p = put(src, 'still.jpg', R.randbytes(1000)); setx(p, 'com.example.note', b'x'); os.chmod(p, 0o444)
    r = run(copy_args(src, dst, log)); print('--- 0444 files with attributes, first copy:', brief(r), P(log)); print('     ', show(dst, 'Garamond'), '|', show(dst, 'still.jpg'))
    for f in ('Garamond', 'still.jpg'): os.chflags(src + '/' + f, stat.UF_IMMUTABLE)
    r = run(copy_args(src, dst, log)); print('    the person locks them on the source; copy again:', brief(r)); print('     ', P(log)); print('     ', show(dst, 'Garamond'), '|', show(dst, 'still.jpg'))
    r = run(copy_args(src, dst, log)); print('    and again:', brief(r)); print('     ', P(log)); print('      compare:', compare(src, dst))
    for f in ('Garamond', 'still.jpg'):
        os.chflags(src + '/' + f, 0)
        if os.path.exists(dst + '/' + f): os.chflags(dst + '/' + f, 0)
