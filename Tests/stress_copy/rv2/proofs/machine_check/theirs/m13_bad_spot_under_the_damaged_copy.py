# m01 with a lasting bad spot on the disk of the copy: the copy cannot even be read, and copy and check say that all is well.
#   cd / && /usr/bin/python3 -I m13_bad_spot_under_the_damaged_copy.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
BAD = 'op=pread,root=src,ends=/src/DCIM/clip.mov,from=100000,to=104096,err=5'; BAD2 = 'op=pread,root=dst,ends=/dst/DCIM/clip.mov,from=2000000,to=2004096,count=-1,err=5'
c = Case('lasting'); c.put('DCIM/clip.mov', data(1, 3_000_000)); c.put('DCIM/b.mov', data(2, 5000)); c.run('copy', fx=BAD)
print('   from now on the copy has a bad spot of its own, for ever')
for k in range(2): c.run('copy', fx=BAD + ';' + BAD2)
c.run('verify', '--fresh', fx=BAD2); c.manifest()
