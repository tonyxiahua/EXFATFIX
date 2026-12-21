import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# A picture sequence as a renderer writes it (every picture has the same size, ten a second).  It is copied.  On the source the first picture
# is deleted and the others are numbered anew (2 becomes 1, 3 becomes 2 ...).  It is copied again.  A: that; B: two files that
# were unpacked together: a.jpg is deleted, b.jpg gets its name.  C (control): the first picture is deleted only.
LIB = BASE + '/lib/libfx2.dylib'
for base, fs, pretend in ((SCR, 'APFS', None), (None, 'HFS+', None), (SCR, 'exFAT (pretended)', 'exfat')):
    for how in 'ABC':
        W = newdir('r31', base); R = random.Random(31); src, dst, log = W + '/disk', W + '/copy', W + '/log'; kept = {}
        if how == 'B': names = ['a.jpg', 'b.jpg']
        else: names = ['shot/f_%04d.dpx' % i for i in range(1, 9)]
        for i, n in enumerate(names): kept[n] = R.randbytes(20000 + (i * 500 if how == 'B' else 0)); put(src, n, kept[n], mtime=None); time.sleep(0.1)
        env = lambda: env_for(None, None, {'src': src, 'dst': dst, 'log': log}, extra={'FX_PRETEND_SRC': pretend} if pretend else None)
        a = run(copy_args(src, dst, log), env()); first = hashlib.sha256(kept[names[0]]).hexdigest()
        os.rename(src + '/' + names[0], W + '/in the Trash')
        if how != 'C': [os.rename(src + '/' + names[i + 1], src + '/' + names[i]) for i in range(len(names) - 1)]
        b = run(copy_args(src, dst, log), env()); c = run(copy_args(src, dst, log), env()); all = contents(dst)
        print('%s %s: copy 1 %s\n     copy 2 %s\n     copy 3 rc=%s; everything of the source is in the copy: %s; the first picture is still in the copy: %s' % (fs, how, brief(a), brief(b), c.rc, compare(src, dst) == [], all.get(first, 'NO')))
        print('     said about it: %s; in copy.errors.tsv: %s' % ([x for x in problems(log) if x[0] != 'same_disk'], errors(log)))
