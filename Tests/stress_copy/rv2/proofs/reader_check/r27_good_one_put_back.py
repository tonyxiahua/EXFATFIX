import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# A film on the disk has gone bad without a word from the disk (wrong bytes in it, size and dates are right).  It is copied: fine, the copier
# cannot know.  The person sees that it does not play, and puts the good one from another backup in its place on the source, with
# the Finder (which keeps the dates; `ditto` does the same).  Then the disk is copied again into the same copy.
LIB = BASE + '/lib/libfx2.dylib'
for base, fs, pretend in ((SCR, 'APFS', None), (None, 'HFS+', None), (SCR, 'exFAT (pretended)', 'exfat')):
    W = newdir('r27', base); R = random.Random(27); src, dst, log = W + '/disk', W + '/copy', W + '/log'
    good = R.randbytes(3 << 20); other = put(W, 'another backup/A001.mov', good, mtime=1_700_000_000)
    os.makedirs(src + '/Day 1'); put(src, 'Day 1/A002.mov', R.randbytes(1 << 20)); p = src + '/Day 1/A001.mov'
    subprocess.run(['/usr/bin/ditto', other, p], check=True); s = os.lstat(p)
    with open(p, 'r+b') as f: f.seek(1 << 20); f.write(bytes(256 << 10))       # 256 KiB of it have gone bad on the disk
    os.utime(p, ns=(s.st_atime_ns, s.st_mtime_ns)); bad = sha(p)
    env = lambda: env_for(None, None, {'src': src, 'dst': dst, 'log': log}, extra={'FX_PRETEND_SRC': pretend} if pretend else None)
    a = run(copy_args(src, dst, log), env()); one = sha(dst + '/Day 1/A001.mov') == bad
    os.rename(p, W + '/in the Trash'); subprocess.run(['/usr/bin/ditto', other, p], check=True); t = os.lstat(p)
    print('%s: put back by ditto: size %s, date %s, creation date %s, inode %s' % (fs, *('same' if x else 'OTHER' for x in (s.st_size == t.st_size, s.st_mtime_ns == t.st_mtime_ns, s.st_birthtime == t.st_birthtime, s.st_ino == t.st_ino))))
    print('   copy 1 (the bad one is on the source): %s  bad one copied: %s' % (brief(a), one))
    for n in (2, 3):
        r = run(copy_args(src, dst, log), env()); h = sha(dst + '/Day 1/A001.mov')
        print('   copy %d (the good one is on the source): %s\n        in the copy is: %s' % (n, brief(r), 'the BAD one' if h == bad else 'the good one' if h == sha(other) else '?'))
    v = run(['verify', dst, '--log', log, '--fresh']); print('   verify --fresh: rc=%d %s' % (v.rc, v.out.strip()[-120:]))
    print('   problems.tsv:', [x for x in problems(log) if x[0] != 'same_disk'], ' source in copy.source.json:', json.load(open(log + '/copy.source.json')).get('format'))
