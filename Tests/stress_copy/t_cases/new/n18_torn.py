import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# C18: the log disk gets full in the middle of a line of the manifest, inside the path in the copy; then there is room again
for at in ('in the path in the copy', 'in the path on the source', 'in the checksum'):
    W = newdir('n18', SCR + '/new'); R = random.Random(18); src, dst, log = W + '/src', W + '/dst', W + '/log'
    for i in range(5): put(src, 'Reel/clip%d.mov' % i, R.randbytes(1000 + i))
    roots = dict(src=src, dst=dst, log=log); full = len('OK\t1002\t1700000000\t1700000000\t') + len(str(os.stat(src + '/Reel/clip2.mov').st_ino)) + 1 + 64 + 1
    n = full + {'in the path in the copy': len('Reel/clip2.mov\tReel/cl'), 'in the path on the source': len('Reel/cl'), 'in the checksum': -20}[at]
    r = run(copy_args(src, dst, log), env_for('op=write,root=log,path=manifest,skip=3,short=%d,count=1;op=write,root=log,path=manifest,skip=3,err=28' % n, roots=roots, log=W + '/fx.log')); print('--- line cut', at); print('   1st run:', brief(r), [m[:120] for m in r.logs() if 'FATAL' in m]); print('   last line: %r' % get(log + '/copy.manifest.tsv').split(b'\n')[-1])
    for k in (2, 3):
        r = run(copy_args(src, dst, log), env_for(None, None, roots)); print('   run %d: %s | problems.tsv %s | same as the source: %s' % (k, brief(r), [p for p in problems(log) if p[0] != 'same_disk'], compare(src, dst) == []))
    r = run(['verify', dst, '--log', log], env_for(None, None, roots)); print('   verify: rc=%d %s' % (r.rc, r.out.strip().replace('\n', ' | ')))
