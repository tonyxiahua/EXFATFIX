import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# The most ordinary thing during a copy that takes a day: the person deletes a folder on the source that is not needed (Finder: into the Trash of the disk),
# just while the copier is in it.  A: with subfolders; B: the copier is in the folder itself.  C: control, deleted when the copier is elsewhere.
P = lambda log: [p[:3] for p in problems(log) if p[0] != 'same_disk']
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    for how, hold in (('A: the copier is in a subfolder of it', 'old/sub/c5.txt'), ('B: the copier is in it', 'old/b5.txt'), ('C: the copier is elsewhere', 'zz/z5.txt')):
        W = newdir('r37', base); src, dst, log = W + '/src', W + '/dst', W + '/log'; flag = W + '/now'
        for i in range(10): put(src, 'old/b%d.txt' % i, b'b%d' % i * 50); put(src, 'old/sub/c%d.txt' % i, b'c%d' % i * 50); put(src, 'zz/z%d.txt' % i, b'z%d' % i * 50); put(src, 'aa/a%d.txt' % i, b'a%d' % i * 50)
        os.makedirs(src + '/.Trashes/501')
        p = start(copy_args(src, dst, log), env_for('op=open,root=src,path=%s,count=1,err=0,delay=1200,touch=%s' % (hold, flag), None, {'src': src})); t0 = time.time()
        while not os.path.exists(flag) and time.time() - t0 < 20: time.sleep(0.02)
        os.rename(src + '/old', src + '/.Trashes/501/old')
        r = finish(p, t0); print('%s, %s\n   run 1: %s\n      %s; differences between source and copy: %s' % (fs, how, brief(r), P(log)[:3], compare(src, dst)))
        for n in (2, 3): r = run(copy_args(src, dst, log)); print('   run %d: %s  %d lines of problems; differences: %s' % (n, brief(r), len(P(log)), compare(src, dst)))
