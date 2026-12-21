import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# As r27, with a whole folder: after trouble with the disk the person puts the folder "Day 1" back from another backup (cp -Rp / ditto / Finder keep the dates).
# In the old one 3 of 6 films had gone bad without a word.  How many are right in the copy after the disk has been copied again?  And: what the app would say.
W = newdir('r40', SCR); R = random.Random(40); src, dst, log = W + '/disk', W + '/copy', W + '/log'; other = W + '/another backup'
for i in range(6): put(other, 'Day 1/A%03d.mov' % i, R.randbytes(200000), 1_700_000_000 + i * 60)
os.makedirs(src); subprocess.run(['/usr/bin/ditto', other + '/Day 1', src + '/Day 1'], check=True); put(src, 'Day 2/B.mov', R.randbytes(1000))
for i in (1, 3, 4):
    p = src + '/Day 1/A%03d.mov' % i; s = os.lstat(p)
    with open(p, 'r+b') as f: f.seek(65536); f.write(bytes(32768))
    os.utime(p, ns=(s.st_atime_ns, s.st_mtime_ns))
r = run(copy_args(src, dst, log)); print('copy 1:', brief(r)); os.rename(src + '/Day 1', W + '/Trash'); subprocess.run(['/usr/bin/ditto', other + '/Day 1', src + '/Day 1'], check=True)
for n in (2, 3):
    r = run(copy_args(src, dst, log)); bad = [f for f in tree(other) if sha(other + '/' + f) != sha(dst + '/' + f)]
    print('Day 1 was put back from the other backup; copy %d: %s -> the app: "%s"\n    films that are bad in the copy: %s; differences between source and copy: %s' % (n, brief(r), '拷好了，校验全部一致' if r.rc == 0 else 'problems', bad, compare(src, dst)))
