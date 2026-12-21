import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# The same folder gets a better name on the source and in the copy (both by hand, the same way), then the disk is copied again.
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    W = newdir('r23b', base); R = random.Random(23); src, dst, log = W + '/src', W + '/dst', W + '/log'
    for i in range(3): put(src, 'Day 1/clip%d.mov' % i, R.randbytes(3000)); put(src, 'Day 2/clip%d.mov' % i, R.randbytes(3000))
    r = run(copy_args(src, dst, log)); print(fs, 'copy 1:', brief(r))
    os.rename(src + '/Day 1', src + '/Day 1 Hamburg'); os.rename(dst + '/Day 1', dst + '/Day 1 Hamburg'); print('     both renamed; differences between source and copy:', compare(src, dst), ' files in the copy: %d, on the source: %d' % (len(tree(dst)), len(tree(src))))
    for n in (2, 3, 4):
        r = run(copy_args(src, dst, log)); last = {v[3]: v[0] for v in verified(log)}
        print('   copy %d: %s\n       problems.tsv %s; the check says: %s; differences between source and copy: %s' % (n, brief(r), P(log), {k: s for k, s in sorted(last.items()) if s != 'OK'}, compare(src, dst)))
    r = run(['verify', dst, '--log', log, '--fresh']); print('   verify --fresh: rc=%d %s' % (r.rc, r.out.strip().replace('\n', ' | ')))
