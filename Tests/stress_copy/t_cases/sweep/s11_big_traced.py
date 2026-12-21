import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/sweep/s.py')).read())
import re
# like s10_big, but the calls that belong to the large file, its temporary file and its record are looked up in a clean run first
S = world(True); W = newdir('s11', BASE + '/new'); roots = dict(src=S, dst=W + '/dst', log=W + '/log')
for k, v in MINE.items(): put(W + '/dst', k, v, 1_600_000_000)
r = run(copy_args(S, W + '/dst', W + '/log'), env_for(None, None, roots, W + '/fx.log', trace=True)); calls = dict(src=[], dst=[], log=[]); n = dict(src=0, dst=0, log=0)
for l in lines(W + '/fx.log'):
    m = re.match(r'\s*[\d.]+ (src|dst|log) (\d+) (\S+) (.*) \S+ \S+$', l)
    if m and ('film.mov' in m.group(4) or '.partial/' in m.group(4)): calls[m.group(1)].append(int(m.group(2)))
print('rc', r.rc, {k: (len(v), v[:3], v[-3:]) for k, v in calls.items()}); sys.stdout.flush()
if not calls['src']: print('\n'.join(lines(W + '/fx.log')[:12])); sys.exit(1)
J = []
for k in calls['src']:
    for e in (EIO, ENOENT, ENXIO, EINTR): J.append(('op=*,root=src,nth=%d,err=%d' % (k, e), None))
    for st in ('stale=1.5,gone=2,cached=0', 'stale=0,gone=2,cached=0', 'stale=1.5,gone=3,cached=1,olderr=6'): J.append((None, 'root=src,nth=%d,%s' % (k, st)))
    for w in ('short=1', 'short=1000000', 'zero=1'): J.append(('op=*,root=src,nth=%d,%s,count=1' % (k, w), None))
for k in calls['dst']:
    for e in (EIO, EINTR, EACCES): J.append(('op=*,root=dst,nth=%d,err=%d' % (k, e), None))
    for w in ('short=1', 'flip=1'): J.append(('op=*,root=dst,nth=%d,%s,count=1' % (k, w), None))
for k in calls['log']:
    for e in (EIO, EINTR): J.append(('op=*,root=log,nth=%d,err=%d' % (k, e), None))
for root in ('src', 'dst', 'log'):
    for k in calls[root]: J += [('op=*,root=%s,nth=%d,err=0,sig=9' % (root, k), None), ('op=*,root=%s,nth=%d,after=1,err=0,sigafter=9' % (root, k), None)]
print(len(J), 'jobs'); sys.stdout.flush()
sweep('big_traced', S, J, par=24, expect=(-9,))
