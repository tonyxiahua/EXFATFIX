import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import os, time
for base in ((_EXFAT_STRESS_HOME + '/t_cases/new'), (_EXFAT_TEST_SCRATCH + '/me_cases')):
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
