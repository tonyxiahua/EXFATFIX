import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# SIGTERM / SIGINT while the copier waits for the lost source disk, while it naps before another try, and while it waits in the 3 s after an error; then the copy goes on
for what, fx, out, wait in (('waiting for the lost disk', None, 'root=src,nth=60,stale=0,gone=300', 8), ('trying a bad spot again and again', 'op=pread,path=/src/film.mov,from=%d,to=%d,err=5' % (9 * MB, 12 * MB), None, 7)):
    for sig in (15, 2):
        W = newdir('n38', SCR + '/new'); R = random.Random(38); src, dst, log = W + '/src', W + '/dst', W + '/log'
        for i in range(12): put(src, 'A/c%02d.mov' % i, R.randbytes(5000))
        put(src, 'film.mov', R.randbytes(13 * MB)); roots = dict(src=src, dst=dst, log=log); t0 = time.time(); p = start(copy_args(src, dst, log), env_for(fx, out, roots, W + '/fx.log')); time.sleep(wait)
        L0 = time.time(); p.send_signal(sig); r = finish(p, t0, 60); print('%-36s signal %2d: ended %.1f s after it, %s; result.json %s' % (what, sig, time.time() - L0, brief(r), result(log)))
        r = run(copy_args(src, dst, log)); print('      again: %s; as the source: %s' % (brief(r), compare(src, dst) == []))
