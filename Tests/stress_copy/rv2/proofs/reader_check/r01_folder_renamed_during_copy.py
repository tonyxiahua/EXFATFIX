import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# While the copy runs, the person renames (or deletes) a folder on the source disk.  What does the copy say, now and at every later run?
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
def scen(name, act, n=12):
    W = newdir('r01', SCR); R = random.Random(1); src, dst, log = W + '/src', W + '/dst', W + '/log'
    put(src, 'A/first.mov', R.randbytes(1000))
    for i in range(n): put(src, 'Day 1/clip%02d.mov' % i, R.randbytes(1000))
    put(src, 'Z/last.mov', R.randbytes(1000))
    roots = dict(src=src, dst=dst, log=log); print('---', name)
    t0 = time.time(); p = start(copy_args(src, dst, log), env_for('op=pread,path=/src/Day 1,err=0,delay=300', None, roots, W + '/fx.log'))
    while not os.path.exists(dst + '/Day 1/clip02.mov'): time.sleep(0.05)
    act(src, W)
    r = finish(p, t0); print('   run 1:', brief(r), '%.1f s' % r.secs); pr = P(log); print('   problems.tsv (%d):' % len(pr), pr[:3]); print('   differences to the source as it is now:', [x for x in compare(src, dst) if 'DATE' not in x[0]])
    r = run(copy_args(src, dst, log)); print('   run 2, nothing disturbs it:', brief(r)); pr = P(log); print('   problems.tsv (%d):' % len(pr), pr[:2]); print('   differences to the source:', [x for x in compare(src, dst) if 'DATE' not in x[0]])
    r = run(copy_args(src, dst, log)); print('   run 3:', brief(r)); r = run(['verify', dst, '--log', log]); print('   verify: rc=%d %s' % (r.rc, r.out.strip()))
scen('the folder gets another name', lambda src, W: os.rename(src + '/Day 1', src + '/Day 1 - Hamburg'))
scen('the folder is deleted (moved to another disk by the person)', lambda src, W: os.rename(src + '/Day 1', W + '/taken away'))
scen('one file of the folder gets another name', lambda src, W: os.rename(src + '/Day 1/clip08.mov', src + '/Day 1/clip08 good.mov'))
