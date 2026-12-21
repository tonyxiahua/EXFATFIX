import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# the same with a bigger disk: one failed read (good on the second try), 2 s later the disk is pulled while the attributes of a file are read, back after 5 s
W = newdir('n21b', SCR + '/new'); R = random.Random(22); src, dst, log = W + '/src', W + '/dst', W + '/log'
put(src, 'A/first.mov', R.randbytes(600_000))
for i in range(6000):
    p = put(src, 'Shoot %04d/clip.mov' % i, b'%d' % i * 20)
    if i < 40: setx(p, 'com.apple.metadata:_kMDItemUserTags', b'Red'); os.utime(p, (1.7e9, 1.7e9))
roots = dict(src=src, dst=dst, log=log)
r = run(copy_args(src, dst, log), env_for('op=pread,path=/src/Shoot 00,err=0,delay=100;op=pread,path=/src/A/first.mov,err=5,count=1', 'root=src,path=/src/Shoot 0012/clip.mov,op=listxattr,stale=1.5,gone=4,cached=0', roots, W + '/fx.log'), 300)
print(brief(r), '%.0f s' % r.secs); print([m[:200] for m in r.logs() if 'GONE' in m or 'back after' in m or 'FATAL' in m]); P = [p for p in problems(log) if p[0] != 'same_disk']; print('problems.tsv:', P[:4], len(P)); d = compare(src, dst); print('not the same as the source:', d[:5], len(d))
r = run(copy_args(src, dst, log), env_for(None, None, roots)); P = [p for p in problems(log) if p[0] != 'same_disk']; print('same command again, nothing wrong any more:', brief(r), '| problems.tsv:', P[:4], '| not the same:', compare(src, dst)[:5])
