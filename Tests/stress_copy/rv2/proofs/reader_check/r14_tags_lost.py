import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
import plistlib
# What the person has added to files in the copy (tags, a comment, a lock): when does it go without a word?
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
TAG, COM = 'com.apple.metadata:_kMDItemUserTags', 'com.apple.metadata:kMDItemFinderComment'
def tag(p, *t): setx(p, TAG, plistlib.dumps([x + '\n2' for x in t], fmt=plistlib.FMT_BINARY))
def look(p): x = xattrs(p); return '%s%s' % ([t.split('\n')[0] for t in plistlib.loads(x[TAG])] if TAG in x else 'no tag', ', locked' if os.lstat(p).st_flags & stat.UF_IMMUTABLE else '')
def setup(n=3):
    W = newdir('r14', SCR); R = random.Random(14); src, dst, log = W + '/src', W + '/dst', W + '/log'
    for i in range(n): put(src, 'Reel/clip%d.mov' % i, R.randbytes(5000))
    return W, src, dst, log, R
print('--- A: a copy made by this program, tagged and locked by the person; then the folder with the records is moved away ("what is that for?") and the disk is copied again')
W, src, dst, log, R = setup(); r = run(copy_args(src, dst, log)); tag(dst + '/Reel/clip0.mov', 'Good take'); os.chflags(dst + '/Reel/clip1.mov', stat.UF_IMMUTABLE)
print('    before:', look(dst + '/Reel/clip0.mov'), '|', look(dst + '/Reel/clip1.mov')); os.rename(log, W + '/log put away')
r = run(copy_args(src, dst, log)); print('    copy again:', brief(r), P(log), [l for l in r.logs()][1:]); print('    after: ', look(dst + '/Reel/clip0.mov'), '|', look(dst + '/Reel/clip1.mov'))
print('--- B: the copy is tagged by the person; the file on the source gets longer (a newer version)')
W, src, dst, log, R = setup(); r = run(copy_args(src, dst, log)); tag(dst + '/Reel/clip0.mov', 'Good take'); print('    before:', look(dst + '/Reel/clip0.mov'))
with open(src + '/Reel/clip0.mov', 'ab') as f: f.write(b'more')
r = run(copy_args(src, dst, log)); print('    copy again:', brief(r), P(log)); print('    after: ', look(dst + '/Reel/clip0.mov'))
print('--- C: tagged by the person, nothing changes on the source, normal second run'); W, src, dst, log, R = setup(); r = run(copy_args(src, dst, log)); tag(dst + '/Reel/clip0.mov', 'Good take'); r = run(copy_args(src, dst, log)); print('    copy again:', brief(r), P(log)); print('    after: ', look(dst + '/Reel/clip0.mov'))
print('--- D: tagged in the copy; on the source the same file was only opened in Finder since (that leaves an attribute, the content is the same)'); W, src, dst, log, R = setup(); tag(src + '/Reel/clip0.mov', 'From the source'); r = run(copy_args(src, dst, log)); tag(dst + '/Reel/clip0.mov', 'Good take'); setx(src + '/Reel/clip0.mov', 'com.apple.lastuseddate#PS', bytes(16)); r = run(copy_args(src, dst, log)); print('    copy again:', brief(r), P(log)); print('    after: ', look(dst + '/Reel/clip0.mov'))
