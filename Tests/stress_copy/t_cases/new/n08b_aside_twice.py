import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# two files of the person in DEST: a.mov and "a (原来就在这里的 1).mov" (put aside by an earlier copy).  One look at the second fails at one moment.
W = newdir('n08b', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
put(src, 'a.mov', b'from the disk'); put(dst, 'a.mov', b'mine, second version', 1.6e9); put(dst, 'a (原来就在这里的 1).mov', b'mine, first version', 1.5e9)
r = run(copy_args(src, dst, log), env_for('op=lstat,root=dst,path=a (原来就在这里的 1).mov,err=5,count=1', None, roots, W + '/fx.log')); print(brief(r), [p for p in problems(log) if p[0] != 'same_disk'])
print({f: get(dst + '/' + f) for f in sorted(tree(dst))}); print([l.strip()[:160] for l in lines(W + '/fx.log') if 'FIRED' in l])
