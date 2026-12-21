# N1: is the second unreadable file of the reviewer's script needed?  And what becomes of the half file once the message is gone?
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
BAD = 'op=pread,root=src,ends=/src/DCIM/clip.mov,from=20000000,to=20004096,err=5'
def parts(c):
    print('   half files in the copy: %s; records of them: %s' % ([x for r, d, f in os.walk(c.dst) for x in f if x.endswith('_partial')], [x for r, d, f in os.walk(c.log) if r.endswith('.partial') for x in f]))
c = Case('n1_without_extra'); good = data(1, 34_000_000); c.put('DCIM/clip.mov', good); c.put('DCIM/note.txt', data(2, 3000)); c.run('copy', fx=BAD, quiet=True)
print('   the person tries again and presses Stop in the middle'); c.run('copy', fx=BAD + ';op=pread,root=src,ends=/src/DCIM/clip.mov,from=26000000,to=26000001,count=1,sig=15,err=0', quiet=True)
print('   the person puts the good version from another card into the copy'); c.aside(c.dst + '/DCIM/clip.mov'); c.put('DCIM/clip.mov', good, side='dst'); parts(c)
for i in range(3): c.run('copy')
print('   clip.mov is on the source: %s; clip.mov in the copy is right: %s' % (os.path.exists(c.src + '/DCIM/clip.mov'), rd(c.dst + '/DCIM/clip.mov') == good)); parts(c)
