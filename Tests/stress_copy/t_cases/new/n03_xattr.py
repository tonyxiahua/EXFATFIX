import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# C3: attributes (Finder tags, resource forks: an old font has ALL its data there) that could not be read or written, once
def scen(name, fx):
    W = newdir('n03'); R = random.Random(3); src, dst, log = W + '/src', W + '/dst', W + '/log'
    p = put(src, 'Fonts/Title Font', b''); setx(p, 'com.apple.ResourceFork', R.randbytes(30_000)); setx(p, 'com.apple.metadata:_kMDItemUserTags', b'Red'); os.utime(p, (1.7e9, 1.7e9))
    put(src, 'Fonts/other.txt', b'x' * 100); put(src, 'clip.mov', R.randbytes(100_000))
    roots = dict(src=src, dst=dst, log=log); print('---', name)
    r = run(copy_args(src, dst, log), env_for(fx, roots=roots, log=W + '/fx.log')); print('  1st run:', brief(r), '%.1f s' % r.secs)
    print('     problems.tsv:', [x for x in problems(log) if x[0] != 'same_disk']); print('     differences to the source:', compare(src, dst), '| fork in the copy: %d of 30000 bytes' % len(xattrs(dst + '/Fonts/Title Font').get('com.apple.ResourceFork', b'')))
    r = run(copy_args(src, dst, log)); print('  2nd run, disk fine:', brief(r)); print('     problems.tsv:', [x for x in problems(log) if x[0] != 'same_disk']); print('     differences to the source:', compare(src, dst))
scen('one EIO when the attributes are listed (the disk hiccups for a moment)', 'op=listxattr,path=/src/Fonts/Title Font,err=5,count=1')
scen('one EIO when the resource fork is read', 'op=getxattr,path=/src/Fonts/Title Font,err=5,skip=2,count=1')
scen('the destination cannot store it (disk full: ENOSPC)', 'op=setxattr,path=/dst/Fonts/Title Font,err=28,count=1')
