import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# While a film is being read (that takes long for a large one), the person puts an older, shorter version in its place on the source.
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    for how in ('older and shorter', 'control: older, not shorter'):
        W = newdir('r35', base); R = random.Random(35); src, dst, log = W + '/src', W + '/dst', W + '/log'; flag = W + '/now'
        put(src, 'film.mov', R.randbytes(300000), 1_700_005_000); put(W, 'old/film.mov', R.randbytes(200000 if 'and' in how else 400000), 1_700_001_000)
        p = start(copy_args(src, dst, log), env_for('op=pread,root=src,path=film.mov,count=1,err=0,delay=1500,touch=' + flag, None, {'src': src})); t0 = time.time()
        while not os.path.exists(flag) and time.time() - t0 < 20: time.sleep(0.02)
        os.rename(src + '/film.mov', W + '/film.mov moved away'); os.rename(W + '/old/film.mov', src + '/film.mov')
        r = finish(p, t0); print('%s, %s\n   run 1: %s\n      %s; differences between source and copy: %s' % (fs, how, brief(r), P(log), compare(src, dst)))
        for n in (2, 3): r = run(copy_args(src, dst, log)); print('   run %d: %s\n      %s; differences between source and copy: %s' % (n, brief(r), P(log), compare(src, dst)))
