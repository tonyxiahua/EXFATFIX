import os, time
for base in ('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/t_cases/new', '/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/me_cases'):
    p = base + '/speedtest.bin'
    b = os.urandom(1 << 20)
    t = time.time()
    with open(p, 'wb') as f:
        for i in range(200): f.write(b)
        f.flush(); os.fsync(f.fileno())
    w = time.time() - t
    t = time.time(); n = 300
    d = base + '/speedsmall'; os.makedirs(d, exist_ok=True)
    for i in range(n):
        with open(d + '/%d' % i, 'wb') as f: f.write(b[:1000])
    s = time.time() - t
    print(base[:30], '200 MB in %.2f s; %d small files in %.2f s' % (w, n, s))
