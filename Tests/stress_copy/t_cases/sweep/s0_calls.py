import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/sweep/s.py')).read())
# how many calls of each kind are there under each root in a run without faults?
for big in (False, True):
    S = world(big); W = newdir('calls', BASE + '/sweep'); dst, log = W + '/dst', W + '/log'
    for k, v in MINE.items(): put(dst, k, v, 1_600_000_000)
    r = run(copy_args(S, dst, log), env_for(roots=dict(src=S, dst=dst, log=log), log=W + '/fx.log', trace=True))
    print(brief(r), compare(S, dst), problems(log)); L = lines(W + '/fx.log'); print([l for l in L[-12:]])
