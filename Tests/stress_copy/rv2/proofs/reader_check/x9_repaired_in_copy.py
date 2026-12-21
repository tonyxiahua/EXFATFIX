import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# C1, my own: the other way to repair.  The film is bad on the source (nobody noticed), it was copied.  The person puts the good one (same size, same
# dates) in its place in the COPY, with ditto as Finder does, and goes on with the program.
LIB = BASE + '/lib/libfx2.dylib'
for base, fs, pretend in ((SCR, 'APFS', None), (None, 'HFS+', None), (SCR, 'exFAT (pretended)', 'exfat')):
    W = newdir('x9', base); R = random.Random(9); src, dst, log = W + '/disk', W + '/copy', W + '/log'; good = R.randbytes(300_000); other = put(W, 'other/A001.mov', good)
    p, c = src + '/Day/A001.mov', dst + '/Day/A001.mov'; os.makedirs(src + '/Day'); put(src, 'Day/A002.mov', R.randbytes(50_000)); subprocess.run(['/usr/bin/ditto', other, p], check=True); s = os.lstat(p)
    with open(p, 'r+b') as f: f.seek(100_000); f.write(bytes(8192))
    os.utime(p, ns=(s.st_atime_ns, s.st_mtime_ns)); bad = sha(p)
    env = lambda: env_for(None, None, {'src': src, 'dst': dst, 'log': log}, extra={'FX_PRETEND_SRC': pretend} if pretend else None)
    print(fs, 'copy 1:', brief(run(copy_args(src, dst, log), env()))); time.sleep(1.1)
    os.rename(c, W + '/in the Trash'); subprocess.run(['/usr/bin/ditto', other, c], check=True)
    for n in (2, 3, 4):
        r = run(copy_args(src, dst, log), env()); all = contents(dst)
        print('   good one in the copy; copy %d: %s\n      problems: %s; the check: %s\n      A001.mov is the %s one; the good one is: %s' % (n, brief(r), [x[:2] for x in problems(log) if x[0] not in ('same_disk', 'exfat_over_16tib')], [v[0] for v in verified(log) if v[0] not in ('OK',)][-1:], 'good' if sha(c) == sha(other) else 'BAD', all.get(sha(other), 'NOT THERE ANY MORE')))
