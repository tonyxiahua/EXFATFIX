import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# M5, my own: the file that is there already with the right content is read-only (a Finder copy of a read-only file); the source has attributes.
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    W = newdir('x10', base); R = random.Random(10); src, dst, log = W + '/disk', W + '/copy', W + '/log'; d = R.randbytes(50000)
    p = put(src, 'Reel/c0.mov', d); setx(p, 'com.example.note', b'from the source'); os.utime(p, (1.7e9, 1.7e9)); q = put(dst, 'Reel/c0.mov', d); setx(q, 'com.example.mine', b'mine'); os.chmod(q, 0o444)
    for n in (1, 2):
        r = run(copy_args(src, dst, log)); print('%s copy %d: %s\n    %s | in the copy: mode %o, %s' % (fs, n, brief(r), [x[:2] for x in problems(log) if x[0] != 'same_disk'], os.lstat(q).st_mode & 0o777, xattrs(q)))
