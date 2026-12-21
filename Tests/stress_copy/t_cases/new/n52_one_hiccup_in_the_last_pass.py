import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# everything has been copied in the first pass; in the second one the disk answers ONE call with an error
P = lambda: [p for p in problems(log) if p[0] != 'same_disk']
for what, rule in (('listing of "Day 1", EIO', 'op=opendir,exact=SRC/Day 1,skip=1,count=1,err=5'), ('listing of "Day 1", EINTR', 'op=opendir,exact=SRC/Day 1,skip=1,count=1,err=4'), ('lstat of the film a0.mov, EIO', 'op=lstat,exact=SRC/Day 1/a0.mov,skip=1,count=1,err=5'), ('listing of the top folder, EIO', 'op=opendir,exact=SRC,skip=1,count=1,err=5')):
    W = newdir('n52'); src, dst, log = W + '/src', W + '/dst', W + '/log'
    for d in ('Day 1', 'Day 2'):
        for i in range(3): put(src, '%s/a%d.mov' % (d, i), b'%d' % i * 3000)
    r = run(copy_args(src, dst, log), env_for(rule.replace('SRC', src), None, dict(src=src, dst=dst, log=log), W + '/fx.log')); print('%-34s %s %.1f s' % (what, brief(r), r.secs)); print('     problems.tsv:', P(), '| log:', [m[:150] for m in r.logs() if 'FATAL' in m], '| the copy is as the source:', compare(src, dst) == [], '|', [l.strip()[:60] for l in lines(W + '/fx.log') if 'FIRED' in l])
