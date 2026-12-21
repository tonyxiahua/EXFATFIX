import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# how much memory do copy and verify need for many files?
def usage(p): return int([l for l in lines(p) if 'maxfootprint' in l][-1].split('maxfootprint=')[1].split()[0]) / 1e6
for n in (4000, 16000):
    W = newdir('n34', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'
    for i in range(n): put(src, 'Project %03d/some longer name of a clip %06d.mov' % (i // 100, i), b'%d' % i * 8)
    roots = dict(src=src, dst=dst, log=log)
    r = run(copy_args(src, dst, log, verify=False), env_for(None, None, roots, W + '/c.log')); print('%6d files: copy   %s %.0f s, %.0f MB' % (n, 'rc=%d' % r.rc, r.secs, usage(W + '/c.log')))
    r = run(['verify', dst, '--log', log], env_for(None, None, roots, W + '/v.log')); print('              verify rc=%d %.0f s, %.0f MB  %s' % (r.rc, r.secs, usage(W + '/v.log'), r.out.strip()[-90:]))
    os.makedirs(W + '/empty'); r = run(['verify', W + '/empty', '--log', log], env_for(None, None, dict(roots, dst=W + '/empty'), W + '/m.log')); print('              verify of an empty folder rc=%d %.0f s, %.0f MB  %s' % (r.rc, r.secs, usage(W + '/m.log'), r.out.strip()[-90:]))
    r = run(copy_args(src, dst, log), env_for(None, None, roots, W + '/c2.log')); print('              copy --verify again rc=%d %.0f s, %.0f MB' % (r.rc, r.secs, usage(W + '/c2.log')))
