# A clip was copied; later the person deletes it on the source AND in the copy (or renames its folder on both sides, to keep them alike).
# From then on the check says "missing" at every run, for ever; copy without check says 0; no list names a way out, only a new log folder helps.
#   cd / && /usr/bin/python3 -I m03_gone_on_both_sides.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
c = Case('deleted_on_both'); c.put('DCIM/a.mov', data(1, 5000)); c.put('DCIM/b.mov', data(2, 6000)); c.run('copy')
print('   the person deletes DCIM/b.mov on the disk and in the copy'); c.aside(c.src + '/DCIM/b.mov'); c.aside(c.dst + '/DCIM/b.mov')
c.run('copy', verify=False)
for k in range(2): c.run('copy')
c.run('verify', '--fresh'); c.manifest()

c = Case('renamed_on_both'); c.put('DCIM/a.mov', data(1, 5000)); c.put('DCIM/b.mov', data(2, 6000)); c.run('copy')
print('   the person calls the folder DCIM "Day 1", on the disk and in the copy'); os.rename(c.src + '/DCIM', c.src + '/Day 1'); os.rename(c.dst + '/DCIM', c.dst + '/Day 1')
for k in range(3): c.run('copy')
c.run('verify', '--fresh'); c.manifest(); c.tree()
