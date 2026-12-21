import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# A large film has gone bad in its first part (wrong bytes, the disk says nothing).  While it is being copied the person presses stop, puts the good
# one from another backup in its place on the source (`ditto`, like the Finder, keeps the dates), and goes on.
LIB = BASE + '/lib/libfx2.dylib'
for base, fs, pretend in ((SCR, 'APFS', None), (None, 'HFS+', None), (None, 'exFAT (pretended)', 'exfat')):
    W = newdir('r32', base); R = random.Random(32); src, dst, log = W + '/disk', W + '/copy', W + '/log'
    good = R.randbytes(34 * MB); other = put(W, 'another backup/film.mov', good, mtime=1_700_000_000); os.makedirs(src); p = src + '/film.mov'
    subprocess.run(['/usr/bin/ditto', other, p], check=True); s = os.lstat(p)
    with open(p, 'r+b') as f: f.seek(1 << 20); f.write(bytes(256 << 10))
    os.utime(p, ns=(s.st_atime_ns, s.st_mtime_ns)); ex = {'FX_PRETEND_SRC': pretend} if pretend else None; roots = {'src': src, 'dst': dst, 'log': log}
    a = run(copy_args(src, dst, log), env_for('op=pread,root=src,path=film.mov,from=%d,to=%d,count=1,sig=15' % (25 * MB, 99 * MB), None, roots, extra=ex))
    half = [f for f in tree(dst) if 'partial' in f]
    os.rename(p, W + '/in the Trash'); subprocess.run(['/usr/bin/ditto', other, p], check=True)
    b = run(copy_args(src, dst, log), env_for(None, None, roots, extra=ex)); c = run(copy_args(src, dst, log), env_for(None, None, roots, extra=ex)); v = run(['verify', dst, '--log', log, '--fresh'])
    g = get(dst + '/film.mov') if os.path.exists(dst + '/film.mov') else b''
    print('%s: run 1 (stop): %s, half: %s\n     run 2: %s\n     run 3: %s\n     verify --fresh: rc=%d %s' % (fs, brief(a), half, brief(b), brief(c), v.rc, v.out.strip()[-118:]))
    print('     the copy is the good film: %s; it is the bad one: %s; places that are wrong in it: %s; said: %s' % (g == good, g == get(W + '/in the Trash'), [i for i in range(0, len(good), 1 << 18) if g[i:i + (1 << 18)] != good[i:i + (1 << 18)]][:5], [x for x in problems(log) if x[0] != 'same_disk']))
