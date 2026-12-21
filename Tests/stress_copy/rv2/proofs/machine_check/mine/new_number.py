# What the number rule costs: (a) every file of the source is replaced by an identical one (restored from a backup: other numbers, same dates), (b) a program saves
# a document "safely" (new file, then the old name: another number, new date), (c) nothing has changed at all
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
c = Case('new_number')
for i in range(20): c.put('seq/f%02d.dng' % i, data(i, 6000), 1_700_000_000)
c.put('Cut.prproj', data(99, 9000), 1_700_000_500); c.run('copy', quiet=True); c.run('copy', quiet=True)
for i in range(20): c.aside(c.src + '/seq/f%02d.dng' % i); c.put('seq/f%02d.dng' % i, data(i, 6000), 1_700_000_000)
print('   (a) all 20 frames are restored from a backup: the same content and dates, other files'); c.run('copy'); c.run('copy', quiet=True)
b = os.stat(c.src + '/Cut.prproj').st_birthtime; c.put('Cut.tmp', data(98, 9500), 1_700_000_500); os.rename(c.src + '/Cut.tmp', c.src + '/Cut.prproj'); os.utime(c.src + '/Cut.prproj', (1_700_900_000,) * 2)
print('   (b) the project is saved anew by writing another file that takes its name (creation date the same: %s)' % (b == os.stat(c.src + '/Cut.prproj').st_birthtime)); c.run('copy'); c.run('copy', quiet=True); c.tree()
