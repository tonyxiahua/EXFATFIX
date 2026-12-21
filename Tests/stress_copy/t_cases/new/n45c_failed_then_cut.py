import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# What the copier knew of a film before the disk was "repaired": it could not read all of it (code 1).  After the repair the film has 0 bytes / is cut.  The same command again.
P = lambda: [p for p in problems(log) if p[0] != 'same_disk']
for case, mb, after in (('small film (3 MB) that could not be opened; now 0 bytes', 3, 0), ('40 MB film, one bad spot, stopped before the second pass: 4 of 5 pieces are kept; now 0 bytes', 40, 0), ('the same film, now cut to 1 MB', 40, MB)):
    W = newdir('n45c'); R = random.Random(47); src, dst, log = W + '/src', W + '/dst', W + '/log'; film = R.randbytes(mb * MB); put(src, 'Reel/film.mov', film); put(src, 'Reel/z.mov', b'z' * 100); roots = dict(src=src, dst=dst, log=log); print('---', case)
    fx = 'op=open,path=/src/Reel/film.mov,err=5' if mb == 3 else 'op=pread,path=/src/Reel/film.mov,from=%d,to=%d,err=5;op=opendir,exact=%s,skip=1,err=0,count=1,sig=15' % (9 * MB, 9 * MB + 4096, src)
    r = run(copy_args(src, dst, log), env_for(fx, None, roots, W + '/fx.log')); print('   run 1:', brief(r), P()); pa = [f for f in tree(dst) if 'partial' in f]
    if pa: b = get(dst + '/' + pa[0]); print('      kept: %s, %d bytes, of these as in the film: %d' % (pa, len(b), sum(4096 for i in range(0, len(b), 4096) if b[i:i + 4096] == film[i:i + 4096])))
    with open(src + '/Reel/film.mov', 'r+b') as f: f.truncate(after)
    os.utime(src + '/Reel/film.mov', (1_700_000_000, 1_700_000_000))
    r = run(copy_args(src, dst, log), env_for(None, None, roots)); print('   run 2:', brief(r), P(), 'result.json code', result(log).get('code')); print('      in the copy:', {f: os.stat(dst + '/' + f).st_size for f in sorted(tree(dst))}, '| log:', [m[:140] for m in r.logs()][1:])
