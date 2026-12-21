import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# C21: version 1 was copied and verified; version 2 was copied (no verify yet) and its copy then got damaged (power cut, disk full elsewhere, bad disk: here cut to half).
def P(log): return [p for p in problems(log) if p[0] != 'same_disk']
for case in ('copy of version 2 cut to half', 'control: no version 1 before'):
    W = newdir('n31', SCR + '/new'); R = random.Random(31); src, dst, log = W + '/src', W + '/dst', W + '/log'; print('---', case)
    put(src, 'Reel/a.mov', R.randbytes(50_000))
    if case[0] == 'c' and 'version 2' in case:
        put(src, 'Reel/cut.prproj', R.randbytes(60_000), 1_700_000_000); print('   version 1, copy --verify:', brief(run(copy_args(src, dst, log))))
    put(src, 'Reel/cut.prproj', R.randbytes(80_000), 1_700_500_000); print('   version 2, copy          :', brief(run(copy_args(src, dst, log, verify=False))))
    p = dst + '/Reel/cut.prproj'
    with open(p, 'r+b') as f: f.truncate(40_000)
    os.utime(p, (1_700_500_000, 1_700_500_000))
    for k in (1, 2):
        r = run(copy_args(src, dst, log, verify=False)); print('   copy again (%d)           : %s | problems.tsv %s | result.json code %s | cut.prproj in the copy %d bytes, as the source: %s' % (k, brief(r), P(log), result(log).get('code'), os.stat(p).st_size, compare(src, dst) == []))
    r = run(copy_args(src, dst, log)); print('   copy --verify            : %s | %s | as the source: %s' % (brief(r), P(log), compare(src, dst) == []))
    r = run(copy_args(src, dst, log)); print('   copy --verify once more  : %s | %s | as the source: %s' % (brief(r), P(log), compare(src, dst) == []))
