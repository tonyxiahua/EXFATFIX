import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# M1, my own: not the folder in hand is renamed, but one further up (two levels above).  And: the same for a folder that is renamed for good,
# then a later run with nothing else going on.  Last: control with a folder that is damaged and vanishes although the parent lists it.
P = lambda log: [p[:3] for p in problems(log) if p[0] != 'same_disk']
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    for what, frm, to in (('the folder itself', 'job/day/cam', 'job/day/cam A'), ('one level up', 'job/day', 'job/day 1'), ('two levels up', 'job', 'job 2026')):
        W = newdir('x2', base); src, dst, log = W + '/src', W + '/dst', W + '/log'; flag = W + '/now'
        for i in range(10): put(src, 'job/day/cam/c%d.mov' % i, b'c%d' % i * 5000); put(src, 'aa/a%d.txt' % i, b'a%d' % i * 50); put(src, 'zz/z%d.txt' % i, b'z%d' % i * 50)
        p = start(copy_args(src, dst, log), env_for('op=open,root=src,path=job/day/cam/c4.mov,count=1,err=0,delay=1200,touch=%s' % flag, None, {'src': src})); t0 = time.time()
        while not os.path.exists(flag) and time.time() - t0 < 20: time.sleep(0.02)
        os.rename(src + '/' + frm, src + '/' + to)
        r = finish(p, t0); print('%s, renamed while the copier is in job/day/cam: %s\n   run 1: %s\n      %s; differences: %s' % (fs, what, brief(r), P(log)[:2], compare(src, dst)))
        for n in (2, 3):
            r = run(copy_args(src, dst, log)); print('   run %d: %s  kinds: %s; differences: %s' % (n, brief(r), sorted({x[0] for x in P(log)}), compare(src, dst)))
