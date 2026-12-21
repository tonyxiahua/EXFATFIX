import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# The source is a folder on the disk.  The disk drops out and comes back, but the folder is no longer there (renamed, or lost by the repair that macOS runs on a disk that was pulled out).
W = newdir('n43', SCR + '/new'); src, dst, log = W + '/disk/Project', W + '/dst', W + '/log'
for i in range(30): put(src, 'c%02d.mov' % i, b'%d' % i * 500)
roots = dict(src=src, dst=dst, log=log); t0 = time.time(); p = start(copy_args(src, dst, log), env_for('op=pread,root=src,err=0,delay=100', 'root=src,nth=60,stale=0,gone=3', roots, W + '/fx.log'))
time.sleep(3); os.rename(src, W + '/disk/Project (renamed)'); time.sleep(40)
alive = p.poll() is None; print('37 s after the disk is back the copier is', 'still waiting' if alive else 'finished'); p.send_signal(15); r = finish(p, t0); print(brief(r)); print([m[:260] for m in r.logs(True) if 'GONE' in m or 'wait' in m or 'back' in m or 'FATAL' in m])
