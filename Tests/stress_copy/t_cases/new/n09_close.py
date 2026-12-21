import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# C9: a network destination (NFS, SMB) may report a write error only when the file is closed; what could not be stored is cut off.  (simulated: close() returns ENOSPC, the file keeps 100000 bytes)
for verify in (False, True):
    W = newdir('n09', SCR + '/new'); R = random.Random(9); src, dst, log = W + '/src', W + '/dst', W + '/log'
    for i in range(3): put(src, 'Reel/clip%d.mov' % i, R.randbytes(300_000 + i))
    roots = dict(src=src, dst=dst, log=log)
    r = run(copy_args(src, dst, log, verify=verify), env_for('op=close,root=dst,path=clip1.mov.exfatdoctor_partial,cut=100000,err=28,count=1', roots=roots, log=W + '/fx.log'))
    print('copy%s: %s | problems.tsv %s | result.json %s | not the same as the source: %s' % (' --verify' if verify else '', brief(r), [p for p in problems(log) if p[0] != 'same_disk'], result(log), compare(src, dst)))
    print('   ', [l.strip()[:200] for l in lines(W + '/fx.log') if 'FIRED' in l])
