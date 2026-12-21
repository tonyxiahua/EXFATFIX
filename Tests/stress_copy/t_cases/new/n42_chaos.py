import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/sweep/s.py')).read())
# everything at random: runs with read errors, short reads, outages (one or two), errors on the destination and on the log disk, kill -9, SIGTERM - one after the other in the same folders; at the end one clean run.
# After every run: rc 0 only if the copy is the same as the source; what was in DEST before is still there somewhere.  argv: trials seed par
TRIALS, SEED, PAR = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]); S = world(True); lock = threading.Lock(); tot = dict(runs=0, rc={}, bad=0)
def trial(t):
    R = random.Random(SEED * 1000 + t); W = newdir('n42'); dst, log = W + '/dst', W + '/log'; roots = dict(src=S, dst=dst, log=log); hist = []; trouble = []
    for k, v in MINE.items(): put(dst, k, v, 1_600_000_000)
    for step in range(R.randrange(4, 8)):
        fx, out, sig = [], [], None
        for _ in range(R.choice([0, 1, 1, 2])):
            root = R.choice(['src', 'src', 'dst', 'log']); e = R.choice([EIO, EIO, EINTR, ENXIO, ENOENT, ETIMEDOUT] if root == 'src' else [EIO, EINTR, ENOSPC, EAGAIN])
            # lstat of the destination and attributes are known findings (F8, F3): not here
            op = R.choice(['pread', 'open', 'opendir', 'readdir', 'fstat', 'readlink', 'statfs'] if root == 'src' else ['pwrite', 'open', 'mkdir', 'rename', 'fsync', 'ftruncate', 'close'] if root == 'dst' else ['write', 'open', 'pwrite', 'rename', 'pread'])
            fx.append('op=%s,root=%s,skip=%d,count=%d,err=%d' % (op, root, R.randrange(0, 25), R.choice([1, 1, 2, 5]), e))
        if R.random() < .3: fx.append('op=pread,root=src,skip=%d,count=1,short=%d' % (R.randrange(0, 12), R.choice([1, 4096, 1_000_000])))
        if R.random() < .5: out.append('root=src,nth=%d,stale=%g,gone=%g,cached=%d' % (R.randrange(8, 240), R.choice([0, .5, 1.5]), R.choice([1, 2, 4]), R.choice([0, 1])))
        if out and R.random() < .3: out.append('root=src,nth=%d,stale=%g,gone=2,cached=0' % (R.randrange(240, 400), R.choice([0, 1.5])))
        if R.random() < .5: sig = (R.choice([9, 15]), R.choice([0.05, 0.2, 0.4, 0.7, 1.5, 4]) * R.random())
        t0 = time.time(); p = start(copy_args(S, dst, log, verify=R.random() < .7), env_for(';'.join(fx) or None, ';'.join(out) or None, roots, '%s/fx%d.log' % (W, step)))
        if sig:
            time.sleep(sig[1])
            if p.poll() is None: p.send_signal(sig[0])
        r = finish(p, t0, 200); d = [x for x in compare(S, dst) if x[0] not in ('DIRDATE',)]; hist.append((fx, out, sig, r.rc))
        with lock: tot['runs'] += 1; tot['rc'][r.rc] = tot['rc'].get(r.rc, 0) + 1
        if r.hung: trouble.append('HUNG in run %d' % step)
        if r.rc == 0 and d: trouble.append('run %d: rc 0 but %s' % (step, d[:3]))
        if r.rc not in (0, 1, 2, 3, -9, -15): trouble.append('run %d: rc %s' % (step, r.rc))
    r = run(copy_args(S, dst, log), env_for(roots=roots), 200); d = compare(S, dst); d = [x for x in d if x[0] != 'DIRDATE']
    if r.rc != 0 or d: trouble.append('clean run at the end: rc %s %s %s' % (r.rc, d[:4], problems(log)[:3]))
    v = run(['verify', dst, '--log', log, '--fresh'], env_for()); have = {get(dst + '/' + f) for f in tree(dst) if not os.path.islink(dst + '/' + f) and os.stat(dst + '/' + f).st_size < 20000}; lost = [k for k, x in MINE.items() if x not in have]
    if v.rc != 0: trouble.append('verify --fresh at the end: rc %d %s' % (v.rc, v.out[-200:]))
    if lost: trouble.append('lost: %s' % lost)
    left = [f for f in tree(dst) if 'partial' in f]
    if left: trouble.append('left over: %s' % left)
    with lock:
        tot['bad'] += bool(trouble)
        if trouble: print('trial %d %s: %s' % (t, W, trouble)); [print('      ', h) for h in hist]; sys.stdout.flush()
with concurrent.futures.ThreadPoolExecutor(PAR) as ex: list(ex.map(trial, range(TRIALS)))
print('trials %d, runs %d + a clean one each, exit codes %s, trials with trouble: %d' % (TRIALS, tot['runs'], tot['rc'], tot['bad']))
