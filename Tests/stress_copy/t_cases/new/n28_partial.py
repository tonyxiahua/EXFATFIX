import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# old test t28 with real sizes: what is kept of a half-copied large file, and what becomes of it
C = 8 * MB
def job(name, n, fx1, stop_after, fx2, out1=None):
    W = newdir('n28_' + name.split()[0]); src, dst, log = W + '/src', W + '/dst', W + '/log'; film = random.Random(name).randbytes(n * C - 12345); put(src, 'film.mov', film); o = [name]; roots = dict(src=src, dst=dst, log=log)
    def state():
        f = dst + '/film.mov'; t = f + '.exfatdoctor_partial'; s = []
        if os.path.exists(t): s.append('partial %.2f pieces' % (os.path.getsize(t) / C))
        if os.path.exists(f):
            b = get(f); bad = sum(b[i:i + 4096] != film[i:i + 4096] for i in range(0, len(film), 4096)); z = sum(not any(b[i:i + 4096]) for i in range(0, len(b), 4096)); s.append('film.mov %d bytes, %s' % (len(b), 'the same as the source' if b == film else 'NOT the source: %d blocks of 4 KiB differ, %d are zero' % (bad, z)))
        return '%s; rows %s; bad ranges listed %d; problems.tsv %s' % ('; '.join(s), [m[0] for m in manifest(log)], sum(e[1] == 'bad_range' for e in errors(log)), [p for p in problems(log) if p[0] != 'same_disk'])
    t0 = time.time(); p = start(copy_args(src, dst, log), env_for(fx1, out1, roots, W + '/fx.log'))
    if stop_after: time.sleep(stop_after); p.send_signal(signal.SIGTERM)
    r = finish(p, t0, 900); o.append('   1st run %s, %.0f s: %s' % (brief(r), r.secs, state()))
    if fx2 is not None:
        r = run(copy_args(src, dst, log), env_for(fx2, None, roots), 900); o.append('   2nd run %s, %.0f s: %s | %s' % (brief(r), r.secs, state(), [m for m in r.logs() if 'resum' in m or 'piece' in m]))
    print('\n'.join(o), flush=True)
def ch(a, b): return 'op=pread,path=/src/film.mov,from=%d,to=%d,err=5' % (a * C, b * C)
def few(a): return 'op=pread,path=/src/film.mov,from=%d,to=%d,err=5' % (a * C + 4096, a * C + 12288)
slow = ';op=pread,path=/src/film.mov,err=0,delay=300'
jobs = [('b gives up on the last 8 pieces', 12, ch(4, 12), 0, ''),
        ('c stopped after a bad place, then readable', 24, few(3) + slow, 11, ''),
        ('d stopped after a bad place, still bad', 24, few(3) + slow, 11, few(3)),
        ('e stopped on the last piece of a damaged file', 6, few(1) + ';op=pread,path=/src/film.mov,from=%d,to=%d,err=0,delay=12000' % (5 * C, 6 * C), 12, ''),
        ('f disk gone in the middle for 60 s', 8, 'op=pread,path=/src/film.mov,err=0,delay=100', 0, None, 'root=src,op=pread,skip=4,stale=1.5,gone=8'),
        ('g bad place AND the disk goes in the middle of reading it', 8, few(3) + slow, 0, None, 'root=src,op=pread,skip=7,stale=1.5,gone=4'),
        ('h whole last piece unreadable', 5, ch(4, 5), 0, ''),
        ('i last 4 KiB of the file unreadable', 5, 'op=pread,path=/src/film.mov,from=%d,to=%d,err=5' % (5 * C - 12345 - 100, 5 * C), 0, None)]
th = [threading.Thread(target=job, args=j) for j in jobs]; [t.start() for t in th]; [t.join() for t in th]
