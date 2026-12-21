import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# The source is itself a copy made by this program: it has the folder 原盘废纸篓里的文件, and a Trash of its own.  The same name in both, other sizes.
def P(log): return [p for p in problems(log) if p[0] != 'same_disk']
W = newdir('n36b', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'
put(src, '原盘废纸篓里的文件/501/clip.mov', b'A' * 5000); put(src, '.Trashes/501/clip.mov', b'B' * 7000); put(src, 'a.mov', b'a')
for k in range(1, 6):
    r = run(copy_args(src, dst, log)); fs = [f for f in sorted(tree(dst)) if 'clip' in f]
    print('run %d: %s %s' % (k, brief(r), P(log)[:3])); print('     ', [(f.split('/')[-1], os.stat(dst + '/' + f).st_size) for f in fs])
