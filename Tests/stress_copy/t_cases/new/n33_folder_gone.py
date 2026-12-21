import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# F5 with a folder: run 1 cannot read it (code 1).  Then it disappears from the source (the disk was "repaired", or macOS shows it no longer).  Run 2?
W = newdir('n33', SCR + '/new'); R = random.Random(33); src, dst, log = W + '/src', W + '/dst', W + '/log'
for i in range(3): put(src, 'Day 1/a%d.mov' % i, R.randbytes(3000)); put(src, 'Day 2/b%d.mov' % i, R.randbytes(3000))
roots = dict(src=src, dst=dst, log=log)
r = run(copy_args(src, dst, log), env_for('op=opendir,path=/src/Day 2,err=5', None, roots)); print('run 1 (Day 2 cannot be listed):', brief(r), [p for p in problems(log) if p[0] != 'same_disk'])
os.rename(src + '/Day 2', W + '/Day 2 (no longer shown)')
r = run(copy_args(src, dst, log), env_for(None, None, roots)); print('run 2 (the Mac shows no Day 2):', brief(r), [p for p in problems(log) if p[0] != 'same_disk'], '| result.json', result(log)); print('   manifest:', [m[:1] + m[6:8] for m in manifest(log)][-3:]); print('   log:', [m[:200] for m in r.logs()])
r = run(['verify', dst, '--log', log, '--fresh']); print('verify --fresh: rc=%d %s' % (r.rc, r.out.strip())); print('in the copy:', sorted(tree(dst)))
