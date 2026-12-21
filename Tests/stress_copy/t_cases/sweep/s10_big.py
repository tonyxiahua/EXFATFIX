import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/sweep/s.py')).read())
# the calls that belong to the large file, its temporary file and its record: one fault each, and an outage at each read of the source
S = world(True); J = []
src, dst, log = [133, 134, 135, 136, 137, 138, 139, 140, 141, 142, 143, 144, 242], [99, 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 176, 177, 239, 240, 241, 242, 243, 244, 245, 246, 247, 248, 249], [69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 85, 86]
for k in src:
    for e in (EIO, ENOENT, ENXIO, EINTR): J.append(('op=*,root=src,nth=%d,err=%d' % (k, e), None))
for k in dst:
    for e in (EIO, EINTR, EACCES): J.append(('op=*,root=dst,nth=%d,err=%d' % (k, e), None))
for k in log:
    for e in (EIO, EINTR): J.append(('op=*,root=log,nth=%d,err=%d' % (k, e), None))
for k in src:
    for st in ('stale=1.5,gone=2,cached=0', 'stale=0,gone=2,cached=0', 'stale=1.5,gone=3,cached=1,olderr=6'): J.append((None, 'root=src,nth=%d,%s' % (k, st)))
for k in [135, 136, 137, 138, 139, 140, 141, 142, 143, 144, 242]:
    for w in ('short=1', 'short=1000000', 'zero=1'): J.append(('op=*,root=src,nth=%d,%s,count=1' % (k, w), None))
for k in [101, 102, 103, 104, 105, 106, 107, 108, 109, 110]:
    for w in ('short=1', 'flip=1'): J.append(('op=*,root=dst,nth=%d,%s,count=1' % (k, w), None))
print(len(J), 'jobs'); sys.stdout.flush()
sweep('big_calls', S, J, par=48)
