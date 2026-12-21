import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# between two runs a file on the source becomes a folder of the same name / a folder becomes a file
P = lambda: [p for p in problems(log) if p[0] != 'same_disk']
for case in ('a file becomes a folder', 'a folder becomes a file'):
    W = newdir('n44b', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'; put(src, 'Other.mov', b'o' * 100); print('---', case)
    if 'file becomes' in case and case.startswith('a file'): put(src, 'Project', b'one file' * 50)
    else: put(src, 'Project/1.mov', b'1' * 300); put(src, 'Project/2.mov', b'2' * 300)
    print('run 1:', brief(run(copy_args(src, dst, log))), P()); os.rename(src + '/Project', W + '/Project (old)')
    if case.startswith('a file'): put(src, 'Project/1.mov', b'1' * 300)
    else: put(src, 'Project', b'one file' * 50)
    for k in (2, 3):
        r = run(copy_args(src, dst, log)); print('run %d: %s %s' % (k, brief(r), P())); print('      in the copy:', sorted(tree(dst)), '| as the source:', compare(src, dst) == [])
    r = run(['verify', dst, '--log', log, '--fresh']); print('verify --fresh: rc=%d %s' % (r.rc, r.out.strip().replace('\n', ' | ')))
    r = run(copy_args(src, dst, log)); print('copy --verify again: %s %s' % (brief(r), P()))
    r = run(copy_args(src, dst, log)); print('copy --verify again: %s %s' % (brief(r), P()))
