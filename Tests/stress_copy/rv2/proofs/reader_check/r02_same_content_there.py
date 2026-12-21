import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
import plistlib
# The person has copied a part of the disk with Finder already and worked with that copy: coloured tags, a comment, locked the good takes.
# Now the app copies the whole disk to the same folder.  What becomes of the tags and the locks on files that have the same content?
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
TAG = 'com.apple.metadata:_kMDItemUserTags'; COM = 'com.apple.metadata:kMDItemFinderComment'
def look(p):
    s = os.lstat(p); x = {k: plistlib.loads(v) if v[:6] == b'bplist' else v for k, v in xattrs(p).items()}
    return dict(attrs=x, locked=bool(s.st_flags & stat.UF_IMMUTABLE), hidden=bool(s.st_flags & stat.UF_HIDDEN), mtime=int(s.st_mtime), inode=s.st_ino)
def scen(name, base, samedate):
    W = newdir('r02', base); R = random.Random(2); src, dst, log = W + '/src', W + '/dst', W + '/log'; print('---', name)
    for i in range(3):
        d = R.randbytes(5000); put(src, 'Reel/clip%d.mov' % i, d); put(dst, 'Reel/clip%d.mov' % i, d, 1_700_000_000 if samedate else 1_760_000_000)
    setx(dst + '/Reel/clip0.mov', TAG, plistlib.dumps(['Good take\n2'], fmt=plistlib.FMT_BINARY)); setx(dst + '/Reel/clip0.mov', COM, plistlib.dumps('use this one', fmt=plistlib.FMT_BINARY))
    setx(dst + '/Reel', TAG, plistlib.dumps(['Selected\n6'], fmt=plistlib.FMT_BINARY))
    os.utime(dst + '/Reel/clip0.mov', (1_700_000_000,) * 2 if samedate else (1_760_000_000,) * 2)
    os.chflags(dst + '/Reel/clip1.mov', stat.UF_IMMUTABLE)
    for f in ('Reel', 'Reel/clip0.mov', 'Reel/clip1.mov'): print('   before:', f, look(dst + '/' + f))
    r = run(copy_args(src, dst, log)); print('   copy:', brief(r)); print('   problems.tsv:', P(log), '| errors.tsv:', [e[1:] for e in errors(log) if e[1] != 'same_disk'])
    for f in ('Reel', 'Reel/clip0.mov', 'Reel/clip1.mov'): print('   after: ', f, look(dst + '/' + f))
    print('   in the copy:', tree(dst))
scen('APFS, dates as on the source', SCR, True)
scen('HFS+, dates as on the source', None, True)
