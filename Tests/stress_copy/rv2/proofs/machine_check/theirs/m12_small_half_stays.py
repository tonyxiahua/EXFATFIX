# A copy is killed while a small file is being written; the file is gone from the source before the next run: its half copy stays in the copy without a word.
#   cd / && /usr/bin/python3 -I m12_small_half_stays.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
c = Case('small_half'); c.put('DCIM/a.mov', data(1, 5000)); p = c.put('DCIM/b.mov', data(2, 6_000_000))
c.run('copy', fx='op=*,root=dst,ends=b.mov.exfatdoctor_partial,skip=4,count=1,sig=9,err=0'); c.tree()
print('   the person deletes DCIM/b.mov on the disk'); c.aside(p)
for k in range(2): c.run('copy')
c.run('verify', '--fresh'); c.tree()
