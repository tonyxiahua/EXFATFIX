# C1 in the app's layout with several damaged clips: only the one that met the error becomes "YOURS"; what does the last run say when the others are healed?
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
c = Case('c1_several'); n = 4
for i in range(n): c.put('DCIM/c%d.mov' % i, data(i, 400_000))
BAD = ';'.join('op=pread,root=src,ends=/src/DCIM/c%d.mov,from=100000,to=104096,err=5' % i for i in range(n))
c.run('copy', fx=BAD, quiet=True); print('   the cable of the source is changed: it can be read completely now; one error at reading back the copy of c2.mov')
c.run('copy', fx='op=pread,root=dst,ends=/dst/DCIM/c2.mov,count=1,err=5'); print('   copies that are the same as the source: %s' % [i for i in range(n) if rd(c.src + '/DCIM/c%d.mov' % i) == rd(c.dst + '/DCIM/c%d.mov' % i)])
