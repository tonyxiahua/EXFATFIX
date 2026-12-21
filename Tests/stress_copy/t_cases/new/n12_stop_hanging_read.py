exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/t_cases/c.py').read())
# C12: a read that does not come back for a long time (a dying disk, a hanging driver).  Does SIGTERM end the tool?
HANG = 420
def scen(name, size, at, out):
    W = newdir('n12'); src, dst, log = W + '/src', W + '/dst', W + '/log'; put(src, 'film.mov', random.Random(12).randbytes(size))
    roots = dict(src=src, dst=dst, log=log); t0 = time.time()
    p = start(copy_args(src, dst, log, verify=False), env_for('op=pread,path=/src/film.mov,from=%d,to=%d,err=0,delay=%d000' % (at, at + 1, HANG), roots=roots, log=W + '/fx.log'))
    time.sleep(4); p.send_signal(signal.SIGTERM); ts = time.time(); r = finish(p, t0, timeout=HANG + 60)
    out.append('%-70s stop sent after %.0f s; ended %.0f s after that: %s' % (name, ts - t0, time.time() - ts, brief(r)))
out = []; th = [threading.Thread(target=scen, args=a) for a in (('40 MB film, the read of its second piece hangs for %d s' % HANG, 40 * MB, 10 * MB, out), ('3 MB file, the read hangs for %d s' % HANG, 3 * MB, 100, out))]
[t.start() for t in th]; [t.join() for t in th]; print('\n'.join(out))
