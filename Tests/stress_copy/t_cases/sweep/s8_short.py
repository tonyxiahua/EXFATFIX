import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/sweep/s.py')).read())
# short reads, reads that say "end of file", lists that end too early, wrong bits
S = world(False); jobs = []
for rel in ('a.txt', 'Reel/clip1.mov', 'Reel/clip2.mov', 'Reel/Day 2/c.mov', '.Trashes/501/deleted.mov'):
    for k in range(0, 3):
        for what in ('short=1', 'short=100', 'zero=1', 'short=4096,count=3'):
            jobs.append(('op=pread,exact=%s/%s,skip=%d,%s%s' % (S, rel, k, what, '' if 'count' in what else ',count=1'), None))
        jobs.append(('op=pread,exact=%s/%s,skip=%d,zero=1' % (S, rel, k), None)); jobs.append(('op=pread,exact=%s/%s,skip=%d,short=1000' % (S, rel, k), None))
for d in ('', '/Reel', '/Reel/Day 2', '/.Trashes', '/.Trashes/501'):
    for k in range(0, 24): jobs.append(('op=readdir,exact=%s%s,skip=%d,zero=1,count=1' % (S, d, k), None))
for k in range(0, 14):                                                     # the destination: written short / wrong
    for what in ('short=1', 'short=0', 'flip=1'): jobs.append(('op=pwrite,root=dst,skip=%d,%s,count=1' % (k, what), None))
    for what in ('short=1', 'flip=1', 'zero=1'): jobs.append(('op=pread,root=dst,skip=%d,%s,count=1' % (k, what), None))
for k in range(0, 40):
    for what in ('short=1', 'short=0'): jobs.append(('op=write,root=log,skip=%d,%s,count=1' % (k, what), None))
    for what in ('short=1', 'zero=1', 'err=5'): jobs.append(('op=pread,root=log,skip=%d,%s,count=1' % (k, what), None))
sweep('short', S, jobs, par=48)
