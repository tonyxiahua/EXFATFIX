import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# C1, my own: what does that fix do to files that were put back on the source with the SAME content (a folder restored from another backup)?
# The person has tagged and locked their copies.  Nothing has to be replaced: only the line in the list is new.
import plistlib
TAG = 'com.apple.metadata:_kMDItemUserTags'
show = lambda p: '%s%s, inode %d' % (plistlib.loads(xattrs(p)[TAG]) if TAG in xattrs(p) else 'no tag', ', locked' if os.lstat(p).st_flags & 2 else '', os.lstat(p).st_ino)
for base, fs in ((None, 'HFS+'), (SCR, 'APFS')):
    W = newdir('x7', base); R = random.Random(7); src, dst, log = W + '/disk', W + '/copy', W + '/log'
    for i in range(3): put(src, 'Reel/c%d.mov' % i, R.randbytes(50000))
    print(fs, 'copy 1:', brief(run(copy_args(src, dst, log))))
    a, b = dst + '/Reel/c0.mov', dst + '/Reel/c1.mov'; setx(a, TAG, plistlib.dumps(['Good take\n2'], fmt=plistlib.FMT_BINARY)); os.chflags(b, stat.UF_IMMUTABLE)
    print('   before:', show(a), '|', show(b)); time.sleep(1.1)
    os.rename(src + '/Reel', W + '/old Reel'); subprocess.run(['/usr/bin/ditto', W + '/old Reel', src + '/Reel'], check=True)
    r = run(copy_args(src, dst, log)); print('   put back with the same content, copy 2:', brief(r)); print('   after: ', show(a), '|', show(b), '|', tree(dst))
    os.chflags(b, 0)
