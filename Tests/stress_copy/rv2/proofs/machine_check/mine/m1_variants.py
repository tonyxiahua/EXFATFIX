# M1: (a) the folder of the source does not show a clip any more although nobody deleted it (the fault of macOS that this program is about), and the copy of it
# is gone too: that is a loss and must be said; (b) clips moved inside the copy only (source unchanged); (c) clip deleted in the copy only; (d) deleted on the source only
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
def start(name):
    c = Case(name); c.put('DCIM/a.mov', data(1, 5000)); c.put('DCIM/b.mov', data(2, 6000)); c.put('DCIM/c.mov', data(3, 7000)); c.run('copy', quiet=True); return c
c = start('m1a_hidden_and_missing'); c.aside(c.dst + '/DCIM/b.mov'); print('   the folder of the source lists b.mov no more (it is there); the copy of b.mov is missing')
for i in range(2): c.run('copy', fx='op=readdir,root=src,hide=b.mov')
c.run('verify', '--fresh')
c = start('m1b_sorted_in_the_copy'); os.makedirs(c.dst + '/best'); os.rename(c.dst + '/DCIM/b.mov', c.dst + '/best/b.mov'); print('   the person sorts the copy: b.mov lies in "best" now; the source is as it was')
for i in range(2): c.run('copy')
c.tree()
c = start('m1c_deleted_in_the_copy'); c.aside(c.dst + '/DCIM/b.mov'); print('   the person deletes b.mov in the copy only')
for i in range(2): c.run('copy')
c = start('m1d_deleted_on_the_source'); c.aside(c.src + '/DCIM/b.mov'); print('   the person deletes b.mov on the source only')
for i in range(2): c.run('copy')
c = start('m1e_sorted_both'); os.makedirs(c.dst + '/best'); os.makedirs(c.src + '/best'); os.rename(c.dst + '/DCIM/b.mov', c.dst + '/best/b.mov'); os.rename(c.src + '/DCIM/b.mov', c.src + '/best/b.mov'); print('   the person sorts both the same way: b.mov lies in "best" now')
for i in range(3): c.run('copy')
