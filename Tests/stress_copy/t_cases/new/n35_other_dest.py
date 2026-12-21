import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# The same record folder (--log), but another destination, where files with the same names, sizes and dates already are - with other content
# (an older copy made with the Finder, say).  Without the old record they are compared by content.
def P(log): return [p for p in problems(log) if p[0] != 'same_disk']
for used in (False, True):
    W = newdir('n35', SCR + '/new'); R = random.Random(35); src, d1, d2, log = W + '/src', W + '/first copy', W + '/second copy', W + '/log'
    for i in range(4): put(src, 'Reel/clip%d.mov' % i, R.randbytes(20_000)); put(d2, 'Reel/clip%d.mov' % i, R.randbytes(20_000) if i < 2 else get(src + '/Reel/clip%d.mov' % i))
    print('--- the record folder was used for the first copy' if used else '--- new record folder')
    if used: print('   copy to the first disk :', brief(run(copy_args(src, d1, log, verify=False))))
    r = run(copy_args(src, d2, log, verify=False)); print('   copy to the second disk:', brief(r), P(log), 'result.json code', result(log).get('code')); print('   in the second copy, not the same as the source:', compare(src, d2))
    r = run(copy_args(src, d2, log)); print('   copy --verify          :', brief(r), P(log)); print('   not the same:', compare(src, d2))
