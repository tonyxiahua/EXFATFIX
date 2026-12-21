# what the newer Python copier does when the person leaves something out later (--skip-path): the model named for the cure of M1
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
VER = (_EXFAT_STRESS_OLD + '/fix2/python/verify_copy.py')
d = newdir('own2', SCR)
def blob(seed, n=60_000): return bytes(random.Random(seed).randrange(256) for _ in range(1000)) * (n // 1000)
def vfy(t, l):
    p = subprocess.run(['/usr/bin/python3', '-I', VER, l + '/copy.manifest.tsv', t, l], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd='/', env=PLAIN)
    return p.returncode, p.stdout.decode().strip().splitlines()[-1][-260:]
for case in ('failed', 'copied, then thrown out of the copy', 'gone on both sides'):
    w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'
    for i, n in enumerate('abc'): put(s, 'film/%s.mov' % n, blob(i), mtime=1_700_000_000 + i)
    put(s, 'cache/x.bin', blob(9)); put(s, 'cache/y.bin', blob(10))
    if case == 'failed': os.chmod(s + '/cache/x.bin', 0)
    r = py(PY2, s, t, l, ['--tag', 'copy']); print(case); print('   1st rc', r.rc, 'verify', vfy(t, l)[0])
    more = ['--skip-path', 'cache']
    if case != 'failed': os.rename(t + '/cache', w + '/cache thrown away')
    if case == 'gone on both sides': os.rename(s + '/cache', w + '/cache thrown away on the source'); more = []
    for k in (2, 3):
        r = py(PY2, s, t, l, ['--tag', 'copy'] + more); v = vfy(t, l)
        print('   run %d rc %s | verify rc %s %s' % (k, r.rc, v[0], v[1])); ps = [x for x in probs(l) if x[0][:1].isupper()]
        if ps: print('       ', ps)
    if case == 'failed': os.chmod(s + '/cache/x.bin', 0o644)
