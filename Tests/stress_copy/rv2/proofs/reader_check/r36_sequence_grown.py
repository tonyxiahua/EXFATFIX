import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# A picture sequence (all pictures have the same size, several a second) is copied while it is still being rendered or before more of it is
# put there.  Later the rest is there, the person throws the first pictures away and numbers the others anew.  Copied again.
# The dates are left as the program that writes the pictures makes them (nothing is set by this test).
LIB = BASE + '/lib/libfx2.dylib'
for base, fs, pretend in ((None, 'HFS+', None), (SCR, 'exFAT (pretended)', 'exfat'), (SCR, 'APFS', None)):
    W = newdir('r36', base); R = random.Random(36); src, dst, log = W + '/disk', W + '/copy', W + '/log'; env = lambda: env_for(None, None, {'src': src, 'dst': dst, 'log': log}, extra={'FX_PRETEND_SRC': pretend} if pretend else None)
    name = lambda i: 'shot/f_%04d.dpx' % i
    while time.time() % 1 > 0.05: time.sleep(0.005)
    for i in range(1, 13): put(src, name(i), b'frame %04d' % i + R.randbytes(20000), mtime=None); time.sleep(0.04)      # 25 a second
    late = [name(i) for i in range(7, 13)]; os.makedirs(W + '/not there yet'); [os.rename(src + '/' + n, W + '/not there yet/' + os.path.basename(n)) for n in late]
    a = run(copy_args(src, dst, log), env())                       # only the first six are there
    [os.rename(W + '/not there yet/' + os.path.basename(n), src + '/' + n) for n in late]
    os.makedirs(W + '/Trash'); [os.rename(src + '/' + name(i), W + '/Trash/%d' % i) for i in range(1, 7)]; [os.rename(src + '/' + name(i), src + '/' + name(i - 6)) for i in range(7, 13)]
    for k in (2, 3):
        r = run(copy_args(src, dst, log), env()); wrong = [(n, 'is ' + get(src + '/' + n)[:10].decode(), 'in the copy ' + get(dst + '/' + n)[:10].decode()) for n in sorted(os.path.relpath(os.path.join(d, f), src) for d, _, x in os.walk(src) for f in x) if sha(src + '/' + n) != sha(dst + '/' + n)]
        print('%s copy %d: %s\n     wrong in the copy: %d of 6: %s\n     said: %s' % (fs, k, brief(r), len(wrong), wrong[:2], [x for x in problems(log) if x[0] != 'same_disk']))
    v = run(['verify', dst, '--log', log, '--fresh']); print('     verify --fresh: rc=%d %s' % (v.rc, v.out.strip()[-118:]))
