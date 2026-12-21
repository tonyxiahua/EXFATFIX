import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# The manifest lost its end / is gone (power cut of the log disk, an older state from a backup, deleted to begin anew), the list of the verify is still there.
# The files are copied again; the results of the OLD copies are taken for the new ones, because the new lines have the same numbers.
for case in ('manifest gone', 'last 4 rows gone'):
    W = newdir('n47b', SCR + '/new'); R = random.Random(47); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
    for i in range(8): put(src, 'Reel/c%d.mov' % i, R.randbytes(2000 + i))
    print('---', case); print('   copy --verify:', brief(run(copy_args(src, dst, log)))); m = log + '/copy.manifest.tsv'; L = get(m).split(b'\n')
    if case == 'manifest gone': os.rename(m, W + '/old manifest.tsv')
    else: open(m, 'wb').write(b'\n'.join(L[:-5]) + b'\n')
    r = run(copy_args(src, dst, log), env_for('op=pwrite,root=dst,path=c5.mov,flip=1,count=1', None, roots, W + '/fx.log')); print('   copy --verify again, one bit of c5.mov goes wrong on its way to the disk:', brief(r), [p for p in problems(log) if p[0] != 'same_disk']); print('      not the same as the source:', compare(src, dst), [l.strip()[-60:] for l in lines(W + '/fx.log') if 'FIRED' in l])
    r = run(['verify', dst, '--log', log]); print('   verify: rc=%d %s' % (r.rc, r.out.strip())); r = run(['verify', dst, '--log', log, '--fresh']); print('   verify --fresh: rc=%d %s' % (r.rc, r.out.strip().replace('\n', ' | ')))
