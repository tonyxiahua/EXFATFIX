# A clip could only be copied in part (bad spot).  The person gives it up, deletes it on the source, and another, older and smaller clip gets
# its name.  That one is copied whole, but copy says SHRUNK ("only ... is left of it on the disk"), code 1, for ever.
#   cd / && /usr/bin/python3 -I m08_shrunk.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
c = Case('shrunk'); p = c.put('DCIM/C0001.MP4', data(1, 300_000), 1_700_000_000); c.run('copy', fx='op=pread,root=src,ends=/src/DCIM/C0001.MP4,from=100000,to=104096,err=5')
print('   the person deletes the bad clip; a smaller one, taken earlier, gets its name'); c.aside(p); c.put('DCIM/C0001.MP4', data(2, 200_000), 1_690_000_000)
for k in range(3): c.run('copy')
print('   the copy is the same as the source: %s' % (open(c.dst + '/DCIM/C0001.MP4', 'rb').read() == data(2, 200_000)))
