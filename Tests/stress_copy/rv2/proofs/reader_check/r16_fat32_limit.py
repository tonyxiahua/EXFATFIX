import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# FAT32 takes no file of 4 GB or more (the app warns, and copies all the same).  Here every write beyond 40 MB of a file gives EFBIG, as the Mac does there beyond 4 GB.
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
W = newdir('r16', SCR); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
film = random.Random(16).randbytes(48 * MB); put(src, 'a/film.mov', film); put(src, 'a/small.mov', b's' * 1000)
fx = 'op=pwrite,root=dst,path=.mov,from=%d,to=99999999999,err=27;op=pread,path=/dst/a/film,err=0,delay=1;op=pwrite,root=dst,path=/dst/a/film,err=0,delay=1' % (40 * MB)
for k in (1, 2):
    r = run(copy_args(src, dst, log), env_for(fx, None, roots, log=W + '/fx%d.log' % k)); print('run %d: %s %s' % (k, brief(r), P(log))); print('    in the copy:', [(f, os.path.getsize(dst + '/' + f) // MB) for f in tree(dst)], 'MB')
