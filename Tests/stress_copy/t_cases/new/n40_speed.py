import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# the other speeds: does the copy end, is it complete, does a stop work in a pause; an outage in a pause
R = random.Random(40)
for speed, what in (('duty', 'whole copy'), ('duty', 'stop after 6 s'), ('auto', 'stop after 6 s'), ('duty', 'disk away from 6 s to 10 s')):
    W = newdir('n40', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'
    for i in range(200): put(src, 'D%d/c%03d.mov' % (i // 20, i), R.randbytes(3000))
    roots = dict(src=src, dst=dst, log=log); a = [speed if x == 'full' else x for x in copy_args(src, dst, log)]; t0 = time.time()
    p = start(a, env_for('op=open,root=src,err=0,delay=%d' % (40 if 'whole' not in what else 20), 'root=src,nth=300,stale=1,gone=4,cached=0' if 'away' in what else None, roots, W + '/fx.log'))
    if 'stop' in what: time.sleep(6); p.send_signal(15); t1 = time.time()
    r = finish(p, t0, 200); print('%-5s %-26s %s | %.1f s%s | as the source: %s | %s' % (speed, what, brief(r), r.secs, ', %.1f s after the stop' % (time.time() - t1) if 'stop' in what else '', compare(src, dst) == [], [m[:90] for m in r.logs(True) if 'speed' in m or 'GONE' in m or 'back after' in m][:6]))
    if r.rc == 3: r = run(copy_args(src, dst, log)); print('      again: %s; as the source: %s' % (brief(r), compare(src, dst) == []))
