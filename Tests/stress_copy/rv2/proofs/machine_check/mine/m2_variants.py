# M2 in other forms: (a) a file is hidden / locked later on an exFAT source; (b) a FOLDER gets a tag later (exFAT, and the Mac's own format);
# (c) many files after a first copy by 1.2.1: what does the fix cost?  (d) 1.2.1's list, no change at all: does the fix leave the second run alone?
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
TAG = b'bplist00\xa1\x01UGreen\x0a2'
def fl(p): return os.lstat(p).st_flags & (stat.UF_HIDDEN | stat.UF_IMMUTABLE)
which = sys.argv[1:] or 'abcd'
for fake in ('exfat', None):
    n = fake or 'own format'
    if 'a' in which:
        c = Case('m2a_hidden_later'); c.put('DCIM/clip.mov', data(1, 5000)); c.put('DCIM/b.mov', data(2, 5000)); c.run('copy', fake=fake, quiet=True)
        os.chflags(c.src + '/DCIM/clip.mov', stat.UF_HIDDEN); print('   %s: clip.mov is hidden now on the source' % n)
        for i in range(2): c.run('copy', fake=fake, quiet=True); print('   hidden in the copy: %s' % bool(fl(c.dst + '/DCIM/clip.mov')))
    if 'b' in which:
        c = Case('m2b_folder_tag'); c.put('DCIM/day1/clip.mov', data(1, 5000)); c.run('copy', fake=fake, quiet=True); setx(c.src + '/DCIM/day1', TAGS, TAG)
        if fake: c.put('DCIM/._day1', b'\x00\x05\x16\x07\x00\x02\x00\x00Mac OS X        ' + bytes(60) + TAG)
        print('   %s: the folder day1 has a tag now' % n)
        for i in range(2): c.run('copy', fake=fake, quiet=True); print('   the tag is on the folder in the copy: %s' % (getx(c.dst + '/DCIM/day1', TAGS) == TAG))
if 'c' in which:
    c = Case('m2c_121_many'); 
    for i in range(1500): c.put('seq/f%05d.dng' % i, data(i, 300), 1_700_000_000 + i)
    new = EXE; EXE = R + '/exfat-doctor-121'; c.run('copy', verify=False, quiet=True); EXE = new
    for i in range(3): c.run('copy', verify=False, quiet=True); print('   lines in the list: %d' % len(c.rows('copy.manifest.tsv')))
