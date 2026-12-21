# C2 in other circumstances.  (a) three frames deleted, (b) all frames that were copied are deleted and the rest is numbered from 1, (c) the same play when the
# first copy had gone through (the case that the design handles), (d) Stop instead of kill, (e) what version 1.2.1 writes as number, (f) field recorder: tracks of one take
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
def frames(c, n, t=1_700_000_000, per=24):
    for i in range(1, n + 1): c.put('seq/f%04d.dng' % i, data(i, 6000), t + i // per)
def renumber(c, gone, n):
    for i in range(1, gone + 1): c.aside(c.src + '/seq/f%04d.dng' % i)
    for i in range(gone + 1, n + 1): os.rename(c.src + '/seq/f%04d.dng' % i, c.src + '/seq/f%04d.dng' % (i - gone))
def look(c):
    wrong, lost = [], []
    for n in sorted(os.listdir(c.src + '/seq')):
        a = rd(c.src + '/seq/' + n); p = c.dst + '/seq/' + n
        if not os.path.exists(p) or rd(p) != a: wrong.append(n)
        if not have(c.dst, a): lost.append(n)
    print('   frames whose copy is another frame: %s\n   frames that are nowhere in the copy: %s' % (wrong, lost))
which = sys.argv[1:] or 'abcdef'
STOPAT = 'op=open,root=src,ends=/src/seq/f%04d.dng,skip=0,count=1,sig=%d,err=0'
if 'a' in which:
    c = Case('c2a_three_deleted'); frames(c, 23); c.run('copy', fx=STOPAT % (12, 9), quiet=True); renumber(c, 3, 23); c.run('copy', quiet=True); c.run('verify', '--fresh', quiet=True); look(c)
if 'b' in which:
    c = Case('c2b_copied_ones_deleted'); frames(c, 23); c.run('copy', fx=STOPAT % (12, 9), quiet=True); renumber(c, 11, 23); c.run('copy', quiet=True); c.run('verify', '--fresh', quiet=True); look(c)
if 'c' in which:
    c = Case('c2c_first_copy_went_through'); frames(c, 23); c.run('copy', quiet=True); renumber(c, 3, 23); c.run('copy', quiet=True); c.run('verify', '--fresh', quiet=True); look(c)
if 'd' in which:
    c = Case('c2d_stop_button'); frames(c, 23); c.run('copy', fx=STOPAT % (12, 15), quiet=True); renumber(c, 1, 23); c.run('copy', quiet=True); look(c); list_lines(c)
if 'e' in which:
    c = Case('c2e_numbers_of_1.2.1'); frames(c, 3); new = EXE; EXE = R + '/exfat-doctor-121'; c.run('copy', quiet=True, fx='op=open,root=src,ends=/f0002.dng,count=-1,err=5'); EXE = new
    for i in (1, 2, 3): print('     number of f%04d on the source: %d' % (i, os.lstat(c.src + '/seq/f%04d.dng' % i).st_ino))
    list_lines(c)
if 'f' in which:
    c = Case('c2f_tracks'); 
    for i in range(1, 9): c.put('take7/T7_Tr%d.WAV' % i, data(i, 60000), 1_700_000_000)
    c.run('copy', fx='op=open,root=src,ends=/T7_Tr5.WAV,skip=0,count=1,sig=15,err=0', quiet=True)
    print('   tracks 1 and 2 were empty channels: the person deletes them and calls the rest 1 to 6')
    for i in (1, 2): c.aside(c.src + '/take7/T7_Tr%d.WAV' % i)
    for i in range(3, 9): os.rename(c.src + '/take7/T7_Tr%d.WAV' % i, c.src + '/take7/T7_Tr%d.WAV' % (i - 2))
    c.run('copy', quiet=True)
    for i in range(1, 7): print('     Tr%d: right %s, anywhere in the copy: %s' % (i, rd(c.src + '/take7/T7_Tr%d.WAV' % i) == rd(c.dst + '/take7/T7_Tr%d.WAV' % i), have(c.dst, rd(c.src + '/take7/T7_Tr%d.WAV' % i))))
