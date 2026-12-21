# small files: how many per second, 1.2.2 against 1.2.1, in turns
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
where, n, size = (BASE if sys.argv[1] == 'hfs' else SCR), int(sys.argv[2]), int(sys.argv[3])
d = newdir('k01_' + sys.argv[1], where)
for i in range(4):
    for j in range(n): put(d, 'src%d/Ordner %02d/IMG_%05d.JPG' % (i, j // 500, j), bytes([i + 65]) * size)
for i in range(4):
    exe = (EXE, OLD)[i % 2]
    for verify in ((True,) if '--verify' in sys.argv else (False,)):
        t0 = time.time(); r = run(copy_args(d + '/src%d' % i, d + '/dst%d' % i, d + '/log%d' % i, verify), env=PLAIN, exe=exe); t = time.time() - t0
        print('%s  %d files of %d bytes: %.1f s = %.0f files/s   %s' % (('1.2.2', '1.2.1')[i % 2], n, size, t, n / t, brief(r)[:110]), flush=True)
print(d)
