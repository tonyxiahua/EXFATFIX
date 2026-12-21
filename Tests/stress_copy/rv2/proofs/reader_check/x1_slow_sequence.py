import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# C2, my own: the same renumbering as in r31 A, but the pictures were made 3 seconds apart (a slow renderer, a time lapse), so that their
# creation dates tell them apart.  What does the program do with the old copies today?  (and with the fix, for fast ones)
# os.utime to an earlier date moves the creation date back, too (APFS and HFS+ do that).
N = 12
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    for gap in (3, 0):
        W = newdir('x1', base); R = random.Random(31); src, dst, log = W + '/disk', W + '/copy', W + '/log'; names = ['shot/f_%04d.dpx' % i for i in range(1, N + 1)]; kept = {}
        for i, n in enumerate(names):
            kept[n] = R.randbytes(20000); p = put(src, n, kept[n], mtime=1_700_000_000 + gap * i)
        bt = [int(os.lstat(src + '/' + n).st_birthtime) - 1_700_000_000 for n in names]
        a = run(copy_args(src, dst, log))
        os.rename(src + '/' + names[0], W + '/in the Trash'); [os.rename(src + '/' + names[i + 1], src + '/' + names[i]) for i in range(N - 1)]
        b = run(copy_args(src, dst, log)); c = run(copy_args(src, dst, log)); all = contents(dst); first = hashlib.sha256(kept[names[0]]).hexdigest()
        extra = [f for f in tree(dst) if '旧的' in f or '原来就' in f or '不一样' in f]
        twice = [h for h, l in all.items() if len(l) > 1]
        print('%s, pictures %d s apart (creation dates %s...): copy 1 %s\n     copy 2 %s\n     copy 3 rc=%s; everything of the source in the copy: %s; first (deleted) picture still in the copy: %s' % (fs, gap, bt[:4], brief(a), brief(b), c.rc, compare(src, dst) == [], all.get(first, 'NO')))
        print('     files in the copy: %d (source has %d); kept aside under another name: %d, of these also there under their new number: %d; e.g. %s\n     notes: %s' % (len(tree(dst)), N - 1, len(extra), len([f for f in extra if len(all[sha(dst + '/' + f)]) > 1]), extra[:2], [x[:2] for x in problems(log) if x[0] != 'same_disk'][:2]))
