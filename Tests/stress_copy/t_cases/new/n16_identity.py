import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_WORK_VOLUME = _os_env.environ.get("EXFAT_WORK_VOLUME") or _os_env.sys.exit("set EXFAT_WORK_VOLUME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# C16: is the source disk taken for another one although it is there?
def scen(name, fx, secs=40, n=3, extra=None, pre=None):
    W = newdir('n16'); R = random.Random(16); src, dst, log = W + '/src', W + '/dst', W + '/log'
    for i in range(n): put(src, 'Reel/clip%d.mov' % i, R.randbytes(300_000))
    roots = dict(src=src, dst=dst, log=log); r = run(copy_args(src, dst, log), env_for(fx.replace('SRC', src), roots=roots, log=W + '/fx.log', extra=extra), timeout=secs)
    print('%-95s %s %.0f s | files in the copy: %d of %d | %s' % (name, brief(r), r.secs, len([f for f in tree(dst) if f.endswith('.mov')]) if os.path.isdir(dst) else 0, n, [m[:140] for m in r.logs() if 'GONE' in m or 'waiting' in m or 'another disk' in m or 'instead' in m][:4]))
    for l in lines(W + '/fx.log'):
        if 'FIRED' in l: print('       ', l.strip()[:150]); break
delay = ';op=pread,root=src,err=0,delay=300'
scen('no fault', 'op=lstat,path=/nothing')
scen('the UUID cannot be read the first time it is asked for (one EIO)', ('op=getattrlist,exact=' + _EXFAT_WORK_VOLUME + ',err=5,count=1'))
scen('the UUID cannot be read once in the middle', ('op=getattrlist,exact=' + _EXFAT_WORK_VOLUME + ',err=5,skip=3,count=1') + delay)
scen('the UUID can never be read', ('op=getattrlist,exact=' + _EXFAT_WORK_VOLUME + ',err=5') + delay)
scen('the total size of the volume changes while the copy runs (a share, a pool, a resized volume)', 'op=statfs,root=src,grow=1000,skip=4' + delay)
