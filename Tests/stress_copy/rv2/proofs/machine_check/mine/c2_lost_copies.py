# The first copy went through; frames that are safely copied are deleted on the source, the rest is numbered from 1 again; copy again.
# The design copies the renumbered ones again (right) - but what becomes of the copies of the deleted ones, the only ones that are left?
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
N, GONE = 20, 5
c = Case('c2_lost_copies')
for i in range(1, N + 1): c.put('seq/f%04d.dng' % i, data(i, 6000), 1_700_000_000)
c.run('copy', quiet=True)
for i in range(1, GONE + 1): c.aside(c.src + '/seq/f%04d.dng' % i)
for i in range(GONE + 1, N + 1): os.rename(c.src + '/seq/f%04d.dng' % i, c.src + '/seq/f%04d.dng' % (i - GONE))
c.run('copy')
print('   old frames (by their first number) that are nowhere in the copy any more: %s' % [i for i in range(1, N + 1) if not have(c.dst, data(i, 6000))])
print('   frames of the source now that are nowhere in the copy: %s' % [n for n in sorted(os.listdir(c.src + '/seq')) if not have(c.dst, rd(c.src + '/seq/' + n))])
