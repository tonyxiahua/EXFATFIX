# M1, the way an ordinary person gets there: a clip is damaged, the app goes on saying so; the person does not need it and deletes it -
# (f) on the source only, (g) on the source and in the copy, (h) a clip of which nothing could be read, deleted on the source
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
BAD = 'op=pread,root=src,ends=/src/DCIM/b.mov,from=4096,to=8192,err=5'
def start(name, fx):
    c = Case(name); c.put('DCIM/a.mov', data(1, 5000)); c.put('DCIM/b.mov', data(2, 60000)); c.run('copy', fx=fx); return c
which = sys.argv[1:] or 'fgh'
if 'f' in which:
    c = start('m1f_damaged_gone_on_source', BAD); c.aside(c.src + '/DCIM/b.mov'); print('   the person deletes the damaged clip on the source')
    for i in range(2): c.run('copy')
    c.run('verify', '--fresh')
if 'g' in which:
    c = start('m1g_damaged_gone_on_both', BAD); c.aside(c.src + '/DCIM/b.mov'); c.aside(c.dst + '/DCIM/b.mov'); print('   the person deletes the damaged clip on the source and in the copy')
    for i in range(3): c.run('copy')
    c.run('verify', '--fresh')
if 'h' in which:
    c = start('m1h_unreadable_gone_on_source', 'op=pread,root=src,ends=/src/DCIM/b.mov,err=5'); c.aside(c.src + '/DCIM/b.mov'); print('   the person deletes the clip of which nothing could be read')
    for i in range(2): c.run('copy')
    c.run('verify', '--fresh')
