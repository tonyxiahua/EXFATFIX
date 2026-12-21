import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# A disk with one bad spot is pulled out a few seconds after that spot was met.  The 3 s of patience are not given again within 15 s of the last trouble (Copier.settle).
lock = threading.Lock()
def scen(name, bad, at, folders=40, stale=1.5, gone=4, tags=False):
    W = newdir('n21c'); R = random.Random(21); src, dst, log = W + '/src', W + '/dst', W + '/log'
    put(src, 'A/bad.mov', R.randbytes(600_000))
    for i in range(folders):
        p = put(src, 'Shoot %02d/clip.mov' % i, R.randbytes(50_000))
        if tags: setx(p, 'com.apple.metadata:_kMDItemUserTags', b'Red'); os.utime(p, (1.7e9, 1.7e9))
    roots = dict(src=src, dst=dst, log=log); fx = 'op=pread,path=/src/Shoot,err=0,delay=150' + (';op=pread,path=/src/A/bad.mov,from=300000,to=304096,err=5' + (',count=%d' % bad if bad > 0 else '') if bad else '')
    r = run(copy_args(src, dst, log), env_for(fx, 'root=src,path=/src/Shoot %02d/clip.mov,op=%s,stale=%g,gone=%g,cached=1' % (at, 'listxattr' if tags else 'lstat', stale, gone), roots, W + '/fx.log'), 200)
    P = [p for p in problems(log) if p[0] != 'same_disk']; d = compare(src, dst)
    with lock: print('--- %s\n   %s, %.0f s\n   %s\n   problems.tsv: %d lines %s\n   not the same as the source: %d %s' % (name, brief(r), r.secs, [m[:150] for m in r.logs() if 'GONE' in m or 'back after' in m or 'FATAL' in m], len(P), P[:3], len(d), [x for x in d if x[1] != 'A/bad.mov'][:4]), flush=True)
jobs = [('no bad spot before; pulled at folder 20', 0, 20), ('one bad spot (for ever), 4 s later the disk is pulled (folder 12 of 40)', -1, 12), ('one bad spot, pulled near the end of the pass (folder 37 of 40)', -1, 37), ('a read error of a moment (1 failed read), then pulled at folder 12; every clip has a Finder tag', 1, 12, 40, 1.5, 4, True)]
th = [threading.Thread(target=scen, args=j) for j in jobs]; [t.start() for t in th]; [t.join() for t in th]
