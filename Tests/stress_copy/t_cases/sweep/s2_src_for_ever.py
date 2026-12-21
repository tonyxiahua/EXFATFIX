import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/sweep/s.py')).read())
# one kind of call on one item of the source fails every time
S = world(False); it = items(S); jobs = []
for e in (EIO, EINVAL, EACCES, ENOENT, EINTR, ETIMEDOUT):
    for rel, st in sorted(it.items()):
        if rel.startswith('.Spotlight'): continue
        ops = ['opendir', 'readdir', 'lstat', 'listxattr'] if stat.S_ISDIR(st.st_mode) else ['readlink', 'lstat', 'listxattr'] if stat.S_ISLNK(st.st_mode) else ['open', 'pread', 'lstat', 'fstat', 'listxattr', 'getxattr']
        for o in ops: jobs.append(('op=%s,exact=%s/%s,err=%d' % (o, S, rel, e), None))
sweep('src_ever', S, jobs, par=48)
