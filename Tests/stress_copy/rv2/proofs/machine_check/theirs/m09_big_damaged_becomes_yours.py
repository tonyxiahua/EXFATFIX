# m01 again with a file that goes the way of the large ones (40 MB, in pieces): the same happens.
#   cd / && /usr/bin/python3 -I m09_big_damaged_becomes_yours.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
BAD = 'op=pread,root=src,ends=/src/DCIM/clip.mov,from=20000000,to=20004096,err=5'
c = Case('big'); c.put('DCIM/clip.mov', data(1, 40_000_000)); c.run('copy', fx=BAD)
print('   the person tries again; reading the copy back fails once'); c.run('copy', fx=BAD + ';op=pread,root=dst,ends=/dst/DCIM/clip.mov,skip=3,count=1,err=5')
c.run('copy', fx=BAD); c.run('verify', '--fresh'); a, b = open(c.src + '/DCIM/clip.mov', 'rb').read(), open(c.dst + '/DCIM/clip.mov', 'rb').read()
print('   the copy is the same as the source: %s' % (a == b)); c.manifest()
