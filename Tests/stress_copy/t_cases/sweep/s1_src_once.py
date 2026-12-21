exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/t_cases/sweep/s.py').read())
# every single call on the source fails once, with every kind of error
S = world(False); N = 240
for e in (EIO, ENOENT, EINTR, EAGAIN, ETIMEDOUT, EACCES, EINVAL, ENXIO, EPERM):
    sweep('src_once_e%d' % e, S, [('op=*,root=src,nth=%d,err=%d' % (n, e), None) for n in range(1, N + 1)], par=48)
    sys.stdout.flush()
