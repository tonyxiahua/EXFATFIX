import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# after a power cut the lists on the log disk end with a block of zero bytes, or their last rows are gone, or they are empty
P = lambda: [p for p in problems(log) if p[0] != 'same_disk']
for case in ('zeros at the end of both lists', 'last 3 rows of the manifest gone', 'manifest is empty (0 bytes)', 'verified list is empty (0 bytes), one copy is wrong', 'zeros in the middle of the manifest (rows 3 and 4)', 'result.json is empty (0 bytes)', 'source.json is empty (0 bytes)'):
    W = newdir('n47', SCR + '/new'); R = random.Random(47); src, dst, log = W + '/src', W + '/dst', W + '/log'
    for i in range(8): put(src, 'Reel/c%d.mov' % i, R.randbytes(2000 + i))
    r = run(copy_args(src, dst, log)); put(src, 'Reel/new.mov', b'new'); m, v = log + '/copy.manifest.tsv', log + '/copy_verify.verified.tsv'; b = get(m); L = b.split(b'\n')
    if 'both lists' in case: [open(f, 'ab').write(bytes(5000)) for f in (m, v)]
    elif 'last 3' in case: open(m, 'wb').write(b'\n'.join(L[:-4]) + b'\n')
    elif 'manifest is empty' in case: open(m, 'wb').close()
    elif 'verified list' in case: open(v, 'wb').close(); flip(dst + '/Reel/c5.mov', 100)
    elif 'middle' in case: a = len(b'\n'.join(L[:3])) + 1; e = len(b'\n'.join(L[:5])); open(m, 'wb').write(b[:a] + bytes(e - a) + b[e:])
    elif 'result' in case: open(log + '/copy.result.json', 'wb').close()
    elif 'source' in case: open(log + '/copy.source.json', 'wb').close()
    print('---', case); r = run(['verify', dst, '--log', log]); print('   verify       : rc=%d %s %s' % (r.rc, r.out.strip().replace('\n', ' | ')[:200], r.err.strip()[:160]))
    r = run(copy_args(src, dst, log)); print('   copy --verify: %s %s %s; as the source: %s; files %d' % (brief(r), P(), r.err.strip()[:160], compare(src, dst) == [], len(tree(dst))))
    r = run(copy_args(src, dst, log)); print('   once more    : %s %s; as the source: %s; files %d' % (brief(r), P(), compare(src, dst) == [], len(tree(dst))))
