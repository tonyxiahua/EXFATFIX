import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# The large file that is being read at this moment gets another name on the source (or goes to the Trash).  (With files of 50 GB "this moment" lasts ten minutes.)
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
for what in ('renamed', 'deleted'):
    W = newdir('r22', SCR); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
    put(src, 'Reel/A001.mov', random.Random(22).randbytes(34 * MB)); put(src, 'Reel/b.mov', b'b' * 1000)
    p = start(copy_args(src, dst, log), env_for('op=pread,path=/src/Reel/A001,err=0,delay=400', None, roots)); t0 = time.time(); time.sleep(1.2)
    if what == 'renamed': os.rename(src + '/Reel/A001.mov', src + '/Reel/A001 interview.mov')
    else: os.rename(src + '/Reel/A001.mov', W + '/away.mov')
    r = finish(p, t0); print('--- %s while it is read: %s\n     %s\n     differences between source and copy: %s; in the copy: %s' % (what, brief(r), P(log), compare(src, dst), tree(dst)))
    r = run(['verify', dst, '--log', log]); print('    verify: rc=%d %s' % (r.rc, r.out.strip().split('\n')[-1]))
    for k in (2, 3): r = run(copy_args(src, dst, log)); print('    run %d: %s %s' % (k, brief(r), P(log)))
