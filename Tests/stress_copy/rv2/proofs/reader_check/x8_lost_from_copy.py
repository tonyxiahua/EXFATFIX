import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# M2, my own: the other side of it.  The person has deleted films on the source BECAUSE they are in the copy (to make room there).  Then they are lost
# from the copy as well (an accident, a repair of that disk).  That is real news, and the program is the only one who can tell.
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    W = newdir('x8', base); R = random.Random(8); src, dst, log = W + '/disk', W + '/copy', W + '/log'
    for i in range(3): put(src, 'Wedding/c%d.mov' % i, R.randbytes(5000)); put(src, 'Other/o%d.mov' % i, R.randbytes(5000))
    r = run(copy_args(src, dst, log)); print(fs, 'copy 1:', brief(r))
    os.rename(src + '/Wedding', W + '/deleted on the source'); r = run(copy_args(src, dst, log)); print('   deleted on the source to make room, copy 2:', brief(r))
    os.rename(dst + '/Wedding', W + '/lost from the copy')
    for n in (3, 4):
        r = run(copy_args(src, dst, log)); print('   lost from the copy, too; copy %d: %s\n        problems.tsv: %s' % (n, brief(r), [x for x in problems(log) if x[0] != 'same_disk'][:2]))
