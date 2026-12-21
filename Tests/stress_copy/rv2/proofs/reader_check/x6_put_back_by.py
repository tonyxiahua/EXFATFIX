import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# C1, my own: which ways of putting the good film back on the source are noticed?  A film as a camera leaves it: created when the recording began,
# modified 60 s later when it ended.
def born(p, t): subprocess.run(['/usr/bin/SetFile', '-d', time.strftime('%m/%d/%Y %H:%M:%S', time.localtime(t)), p], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
T = 1_700_000_000
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    for how, cmd in (('ditto', ['/usr/bin/ditto']), ('cp -p', ['/bin/cp', '-p']), ('cp', ['/bin/cp']), ('rsync -a', ['/usr/bin/rsync', '-a'])):
        W = newdir('x6', base); R = random.Random(6); src, dst, log = W + '/disk', W + '/copy', W + '/log'; good = R.randbytes(300_000)
        other = put(W, 'other/A001.mov', good, mtime=T + 60); os.utime(other, (T, T)); os.utime(other, (T + 60, T + 60)); p = src + '/Day/A001.mov'; os.makedirs(src + '/Day')
        subprocess.run(['/usr/bin/ditto', other, p], check=True); s = os.lstat(p)
        with open(p, 'r+b') as f: f.seek(100_000); f.write(bytes(8192))
        os.utime(p, ns=(s.st_atime_ns, s.st_mtime_ns)); bad = sha(p); s = os.lstat(p); a = run(copy_args(src, dst, log))
        os.rename(p, W + '/in the Trash'); subprocess.run(cmd + [other, p], check=True); t = os.lstat(p); b = run(copy_args(src, dst, log)); h = sha(dst + '/Day/A001.mov')
        print('%s, put back by %-8s: created %+d s, modified %+d s, number %s -> copy 2 rc=%d, in the copy: %s; aside: %s' % (fs, how, t.st_birthtime - s.st_birthtime, t.st_mtime - s.st_mtime, 'same' if s.st_ino == t.st_ino else 'other', b.rc, 'the BAD one' if h == bad else 'the good one', [f for f in tree(dst) if '(' in f]))
