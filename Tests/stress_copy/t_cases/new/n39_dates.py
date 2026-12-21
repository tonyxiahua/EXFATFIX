import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# the date of a file / of a folder cannot be set at one moment (EIO once); then the same command again without any fault
W = newdir('n39', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'; P = lambda: [p for p in problems(log) if p[0] != 'same_disk']
for i in range(3): put(src, 'Reel/clip%d.mov' % i, b'%d' % i * 5000, 1_500_000_000 + i)
os.utime(src + '/Reel', (1.4e9, 1.4e9)); os.makedirs(src + '/Empty'); os.utime(src + '/Empty', (1.4e9, 1.4e9)); roots = dict(src=src, dst=dst, log=log); day = lambda p: time.strftime('%Y-%m-%d', time.localtime(os.stat(dst + '/' + p).st_mtime))
r = run(copy_args(src, dst, log), env_for('op=setattrlist,root=dst,path=clip1.mov,err=5;op=setattrlist,exact=%s/Empty,err=5' % dst, None, roots, W + '/fx.log')); print('run 1:', brief(r), P()); print('   dates in the copy:', {p: day(p) for p in ('Reel/clip0.mov', 'Reel/clip1.mov', 'Reel', 'Empty')})
r = run(copy_args(src, dst, log)); print('run 2:', brief(r), P()); print('   dates in the copy:', {p: day(p) for p in ('Reel/clip0.mov', 'Reel/clip1.mov', 'Reel', 'Empty')}, '| on the source: clip1', time.strftime('%Y-%m-%d', time.localtime(1_500_000_001)), 'folders', time.strftime('%Y-%m-%d', time.localtime(1.4e9)))
