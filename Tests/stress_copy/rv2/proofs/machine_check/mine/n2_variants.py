# N2: is it really "for ever"?  Finder writes its .DS_Store in the copy anew as soon as the person changes the view of that folder there.
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
BAD = 'op=pread,root=src,ends=/src/DCIM/.DS_Store,from=4096,to=8192,err=5'
c = Case('n2_finder_writes'); c.put('DCIM/.DS_Store', data(1, 8192)); c.put('DCIM/clip.mov', data(2, 5000)); c.run('copy', fx=BAD); c.run('copy')
print('   the person opens the folder of the copy in Finder and changes its view: Finder writes .DS_Store anew'); c.put('DCIM/.DS_Store', data(5, 6148), 1_790_000_000, 'dst')
for i in range(2): c.run('copy')
c.run('verify', '--fresh'); list_lines(c)
