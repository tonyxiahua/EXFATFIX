import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# between two runs a file on the source gets another name that differs only in capital letters - and a new content (saved again under the new name)
P = lambda: [p for p in problems(log) if p[0] != 'same_disk']
W = newdir('n44', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'
put(src, 'Reel/Cut.prproj', b'version 1' * 100); put(src, 'Reel/Other.mov', b'o' * 100)
print('run 1:', brief(run(copy_args(src, dst, log))), P())
os.rename(src + '/Reel/Cut.prproj', src + '/Reel/cut.prproj'); put(src, 'Reel/cut.prproj', b'version 2!' * 120, 1_700_500_000)
for k in (2, 3, 4):
    r = run(copy_args(src, dst, log)); print('run %d: %s %s %s' % (k, brief(r), P(), [m for m in r.logs() if 'MIS' in m or 'SIZE' in m])); print('      in the copy:', sorted(tree(dst)), '| as the source:', compare(src, dst) == [])
r = run(['verify', dst, '--log', log, '--fresh']); print('verify --fresh: rc=%d %s' % (r.rc, r.out.strip().replace('\n', ' | ')))
