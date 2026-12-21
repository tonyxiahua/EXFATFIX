import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# Closing a file of the source gives an error (the disk it was on is gone, or its driver says so late).  Nothing can be lost by that: the copier goes on,
# and it never closes the number of another file instead.
def scene(name, fx=None, out=None):
    W = newdir('n67', SCR + '/new'); R = random.Random(67); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log); bad = []; want = {}
    for i in range(12): want['d%d/small%02d.jpg' % (i % 3, i)] = R.randbytes(3000 + i)
    for i in range(2): want['big/film%d.mov' % i] = R.randbytes(72 * MB + 7 * i)
    for k, v in want.items(): put(src, k, v, 1_700_000_000)
    time.sleep(2.1)
    r = run(copy_args(src, dst, log), env_for(fx, out, roots, log=W + '/fx.log')); fired = sum('close' in l for l in open(W + '/fx.log', errors='replace')) if os.path.exists(W + '/fx.log') else 0
    print('== %s\n   the run      rc=%s %s %s, closes that failed: %d' % (name, r.rc, brief(r).split('=>')[-1][:420], [(p[0], p[1][:60], p[2]) for p in problems(log) if p[0] != 'same_disk'], fired))
    if r.rc != 0: bad.append('it does not go on')
    r = run(copy_args(src, dst, log), env_for(None, None, roots)); print('   run 2, quiet rc=%s %s' % (r.rc, brief(r).split('=>')[-1][:200]))
    if r.rc != 0: bad.append('the next run is not clean')
    for k, v in want.items():
        if not os.path.isfile(dst + '/' + k) or get(dst + '/' + k) != v: bad.append('not right: ' + k)
    print('   ', 'WRONG: ' + '; '.join(bad) if bad else 'RIGHT'); sys.stdout.flush(); return not bad
E = 'op=close,root=src,err=5'
ok = [scene('one small file', 'op=close,root=src,path=small05,count=1,err=5'), scene('one large file', 'op=close,root=src,path=film0,count=1,err=5'), scene('every file', E),
      scene('pulled out inside a large file, the old number cannot be closed', E, 'root=src,op=pread,path=film0,nth=6,stale=1,gone=2,cached=1'),
      scene('the same twice', E, 'root=src,op=pread,path=film0,nth=5,stale=1,gone=2,cached=1;root=src,op=pread,path=film1,nth=7,stale=0.5,gone=2,cached=1'),
      scene('pulled out among small files', E, 'root=src,op=pread,path=small,nth=4,stale=1,gone=2,cached=1')]
print('%d of %d right' % (sum(ok), len(ok)))
