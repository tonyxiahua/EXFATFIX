exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/t_cases/sweep/s.py').read())
# every single call on the log folder fails once / from there on for ever
S = world(False); N = 157
for e in (EIO, EINTR, ENOSPC, EACCES, ENOENT):
    sweep('log_once_e%d' % e, S, [('op=*,root=log,nth=%d,err=%d' % (n, e), None) for n in range(1, N + 1)], par=48); sys.stdout.flush()
for e in (EIO, ENOSPC):
    sweep('log_from_e%d' % e, S, [('op=*,root=log,nth=%d,count=-1,err=%d' % (n, e), None) for n in range(1, N + 1)], par=48); sys.stdout.flush()
