import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# n53: what could not be copied this time, and a copy from before lies there: the list of problems says so.  And not if it is not there, or the person's.
W = newdir('n53'); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log); old = time.time() - 86400
for i in range(8): put(src, 'R/c%d.mov' % i, os.urandom(5000), mtime=1_700_000_000 + i)
put(src, 'R/big.mov', os.urandom(40_000_000), mtime=1_700_000_100)
r = run(copy_args(src, dst, log)); print('first', r.rc, problems(log))
for i in range(8): put(src, 'R/c%d.mov' % i, os.urandom(5000), mtime=1_700_001_000 + i)             # newer versions of all of them
put(src, 'R/big.mov', os.urandom(40_000_000), mtime=1_700_002_100); put(src, 'R/new.mov', b'new' * 500, mtime=1_700_003_000)
os.rename(dst + '/R/c3.mov', W + '/c3'); open(dst + '/R/c4.mov', 'wb').write(b'the person was here')
fx = ['op=open,path=/src/R/c0.mov,err=5', 'op=pread,path=/src/R/c1.mov,err=5', 'op=lstat,path=/src/R/c2.mov,err=5', 'op=open,path=/src/R/c3.mov,err=5', 'op=open,path=/src/R/c4.mov,err=5',
      'op=open,path=/src/R/c5.mov,err=5', 'op=readdir,ends=/src/R,hide=c5.mov,skip=13', 'op=pread,path=/src/R/big.mov,from=8388608,to=8392704,err=5', 'op=open,path=/src/R/new.mov,err=5']
r = run(copy_args(src, dst, log), env_for(';'.join(fx), roots=roots, log=W + '/fx.log')); print('second', r.rc); [print('   ', *p) for p in problems(log)]
r = run(copy_args(src, dst, log)); print('third', r.rc, problems(log), [x for x in compare(src, dst) if x[0] != 'DIRDATE'])
