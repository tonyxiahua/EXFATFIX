import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# C11: two copies at the same time into one destination, each with its own log folder (two cards into one folder)
def scen(name, size, delay, gap, same=False, verify=False):
    W = newdir('n11'); R = random.Random(11); s1, s2, dst = W + '/card1', W + '/card2', W + '/dst'
    A, B = R.randbytes(size), R.randbytes(size)
    put(s1, 'DCIM/C0001.MP4', A, 1.70e9); put(s2, 'DCIM/C0001.MP4', A if same else B, 1.71e9 if not same else 1.70e9)
    ps = []
    for i, s in enumerate((s1, s2)):
        roots = dict(src=s, dst=dst, log=W + '/log%d' % (i + 1))
        ps.append((time.time(), start(copy_args(s, dst, W + '/log%d' % (i + 1), verify=verify), env_for('op=pread,root=src,err=0,delay=%d' % delay, roots=roots, log=W + '/fx%d.log' % (i + 1))))); time.sleep(gap)
    rs = [finish(p, t) for t, p in ps]
    print('---', name)
    for i, r in enumerate(rs): print('   card %d: %s %s' % (i + 1, brief(r), [m for m in r.logs() if 'FATAL' in m]))
    c = contents(dst); h = {hashlib.sha256(A).hexdigest(): 'card 1', hashlib.sha256(B).hexdigest(): 'card 2'}
    for k, fs in c.items():
        if k in h: print('   %s: content of %s' % (fs, h[k]))
        else:
            d = get(dst + '/' + fs[0]); n = 65536; a = sum(d[i:i + n] == A[i:i + n] for i in range(0, len(d), n)); b = sum(d[i:i + n] == B[i:i + n] for i in range(0, len(d), n)); z = sum(not any(d[i:i + n]) for i in range(0, len(d), n))
            print('   %s: %d bytes, NEITHER card: %d pieces of 64 KiB from card 1, %d from card 2, %d zeros, of %d' % (fs, len(d), a, b, z, (len(d) + n - 1) // n))
    for i in (1, 2): print('   manifest %d: %s' % (i, [(m[0], m[5][:8], m[7]) for m in manifest(W + '/log%d' % i)]), [x for x in problems(W + '/log%d' % i) if x[0] != 'same_disk'])
scen('two large files of the same name (64 MB)', 64 * MB, 200, 0.5)
scen('two large files, started 0.1 s apart', 64 * MB, 200, 0.1)
scen('two small files of the same name (24 MB)', 24 * MB, 300, 0.2)
scen('two small files, with --verify', 24 * MB, 300, 0.2, verify=True)
scen('two large files, with --verify', 64 * MB, 200, 0.5, verify=True)
