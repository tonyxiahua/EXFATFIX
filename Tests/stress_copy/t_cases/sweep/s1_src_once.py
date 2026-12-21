import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/sweep/s.py')).read())
# every single call on the source fails once, with every kind of error
S = world(False); N = 240
for e in (EIO, ENOENT, EINTR, EAGAIN, ETIMEDOUT, EACCES, EINVAL, ENXIO, EPERM):
    sweep('src_once_e%d' % e, S, [('op=*,root=src,nth=%d,err=%d' % (n, e), None) for n in range(1, N + 1)], par=48)
    sys.stdout.flush()
