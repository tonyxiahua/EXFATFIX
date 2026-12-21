import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/sweep/s.py')).read())
# every single call on the destination fails once, with every kind of error
S = world(False); N = 240
for e in (EIO, EINTR, EAGAIN, ETIMEDOUT, ENOENT, EACCES, EPERM, EINVAL, ENOSPC, EEXIST, 45):
    sweep('dst_once_e%d' % e, S, [('op=*,root=dst,nth=%d,err=%d' % (n, e), None) for n in range(1, N + 1)], par=48)
    sys.stdout.flush()
