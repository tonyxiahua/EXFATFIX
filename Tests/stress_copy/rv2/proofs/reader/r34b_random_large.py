import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader/c.py')).read())
# Random lives of one large file (33 to 41 MB, copied in pieces, with a record) and a small one: the file changes on the source between the runs,
# runs are killed, stopped, hit by unreadable places, write errors, a full disk; the half copy and its record are damaged.
# At the end two undisturbed runs: code 0, the copy is the file on the source; nothing of the person's is lost; what was complete is kept.
LIB = BASE + '/lib/libfx2.dylib'; A, B = int(sys.argv[1]), int(sys.argv[2]); VERB = 'v' in sys.argv; EX = {'FX_PRETEND_SRC': 'exfat'} if 'exfat' in sys.argv else {}
def life(seed):
    R = random.Random(seed); W = newdir('r34/s%d' % seed, None); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log); trouble = []; T = [1_700_000_000.0]; n = [0]; gone = set()
    def note(*a): VERB and print('     ', *a, flush=True)
    def tick(): T[0] += R.choice([5, 600, 5000]); return T[0]
    def away(p): n[0] += 1; os.rename(p, W + '/away%d' % n[0])
    f = 'D/film.mov'; p, q = src + '/' + f, dst + '/' + f
    put(src, f, R.randbytes(R.choice([33, 36, 41]) * MB + R.randrange(5000)), tick()); put(src, 'D/s.txt', b'small', tick())
    complete = {}
    def go(what, fx=None, kill=False):
        r = run(copy_args(src, dst, log), env_for(fx, None, roots, extra=EX), timeout=200); note('RUN', what, fx or '', '=>', brief(r), [x for x in problems(log) if x[0] != 'same_disk'])
        if r.hung: trouble.append('HUNG')
        if r.rc is not None and r.rc < 0 and not kill: trouble.append('CRASH %s %s' % (r.rc, r.err[:200]))
        if r.rc == 0:
            if compare(src, dst, attrs=False) and any(x[0] == 'changed_in_copy' and x[2] == f for x in problems(log)): note('the person\'s version stays')
            elif compare(src, dst, attrs=False): trouble.append('code 0, but %s' % compare(src, dst, attrs=False)); note('!!', trouble[-1])
            elif os.path.exists(p): complete[sha(p)] = 1
        if not fx and r.rc not in (0, 1): trouble.append('code %s undisturbed %s' % (r.rc, r.err[:200]))
        have = contents(dst) if os.path.isdir(dst) else {}
        for h in list(complete):
            if h not in have and not (os.path.exists(p) and sha(p) == h) and h not in newer: trouble.append('a complete copy is gone'); note('!! a complete copy is gone'); complete.pop(h)
        return r
    newer = set()                                         # versions that a newer, larger or equal version of the same file may replace
    def disturbed():
        k = R.choice(['kill', 'kill', 'kill', 'stop', 'bad', 'badkill', 'werr', 'full', 'logerr', 'quiet']); at = R.randrange(0, 33 * MB, 65536); m = R.randint(1, 60)
        bad = 'op=pread,root=src,path=film.mov,from=%d,to=%d,err=5' % (at, at + R.choice([4096, 70000, 9 * MB]))
        if k == 'kill': go('killed', R.choice(['op=pwrite,root=dst,path=film.mov,nth=%d,sig=9' % R.randint(1, 45), 'op=*,root=dst,nth=%d,sig=9' % m, 'op=*,root=log,nth=%d,sig=9' % m, 'op=pread,root=src,path=film.mov,from=%d,to=%d,count=1,sig=9' % (at, 99 * MB)]), True)
        elif k == 'stop': go('stopped', 'op=pread,root=src,path=film.mov,from=%d,to=%d,count=1,sig=15' % (at, 99 * MB))
        elif k == 'bad': go('a bad place', bad)
        elif k == 'badkill': go('a bad place, and killed', bad + ';op=*,root=dst,nth=%d,sig=9' % R.randint(20, 120), True)
        elif k == 'werr': go('write error', 'op=pwrite,root=dst,path=film.mov,skip=%d,count=%d,err=5' % (R.randint(0, 30), R.choice([1, 99])))
        elif k == 'full': go('disk full', 'op=pwrite,root=dst,path=film.mov,skip=%d,err=28' % R.randint(0, 30))
        elif k == 'logerr': go('error in the lists', 'op=*,root=log,nth=%d,err=%d' % (m, R.choice([5, 28])))
        else: go('quiet')
    def change():
        if not os.path.exists(p): put(src, f, R.randbytes(34 * MB), tick()); note('src: there again, another one'); return
        s = os.lstat(p); old = sha(p); k = R.choice(['none', 'none', 'append', 'middle', 'cut', 'cut same date', 'another', 'touch', 'ren', 'small', 'swapback'])
        if k == 'append':
            with open(p, 'ab') as h: h.write(R.randbytes(R.choice([100, 3 * MB])))
            os.utime(p, (T[0], tick())); newer.add(old)
        elif k == 'middle':
            with open(p, 'r+b') as h: h.seek(R.randrange(s.st_size - 99)); h.write(R.randbytes(99))
            os.utime(p, (T[0], tick())); newer.add(old)
        elif k in ('cut', 'cut same date'):
            os.truncate(p, R.choice([s.st_size - 4096, s.st_size // 2, 33 * MB - 1])) if s.st_size > 33 * MB else None
            os.utime(p, (T[0], tick() if k == 'cut' else s.st_mtime))
        elif k == 'another': away(p); put(src, f, R.randbytes(s.st_size if R.random() < 0.5 else 35 * MB), tick())
        elif k == 'touch': os.utime(p, (T[0], tick()))
        elif k == 'ren': os.rename(p, src + '/D/film2.mov') if not os.path.exists(src + '/D/film2.mov') else None
        elif k == 'small': away(p); put(src, f, b'a small one now', tick())
        else: return
        note('src', k, s.st_size, '->', os.path.exists(p) and os.lstat(p).st_size)
    def harm():
        t = [x for x in tree(dst) if 'exfatdoctor_partial' in x] if os.path.isdir(dst) else []; rec = [x for x in tree(log) if x.startswith('copy.partial/')]
        k = R.choice(['flip', 'flip', 'cut', 'grow', 'away', 'rec away', 'rec cut', 'rec junk', 'delcopy', 'editcopy'])
        if k in ('flip', 'cut', 'grow', 'away') and t:
            x = dst + '/' + t[0]; z = os.lstat(x).st_size
            if k == 'flip' and z > 10: flip(x, R.randrange(z))
            elif k == 'cut': os.truncate(x, R.randrange(z + 1))
            elif k == 'grow': os.truncate(x, z + 70000)
            elif k == 'away': away(x)
        elif k.startswith('rec') and rec:
            x = log + '/' + R.choice(rec); z = os.lstat(x).st_size
            if k == 'rec away': away(x)
            elif k == 'rec cut': os.truncate(x, R.randrange(z + 1))
            else: open(x, 'ab').write(b'junk\tjunk\n\xff\xfe')
        elif k == 'delcopy' and os.path.isfile(q): complete.pop(sha(q), None); away(q)
        elif k == 'editcopy' and os.path.isfile(q): complete.pop(sha(q), None); open(q, 'ab').write(b'edited'); h = sha(q); complete[h] = 1
        else: return
        note('harm', k, t or rec)
    for _ in range(R.randint(2, 5)):
        disturbed()
        if R.random() < 0.5: change()
        if R.random() < 0.35: harm()
    a = go('last 1'); b = go('last 2'); P = [x for x in problems(log) if x[0] != 'same_disk']
    if b.rc != 0:
        big = [x for x in P if x[0][0].isupper()]; last = {v[3]: v[0] for v in verified(log)}; miss = [k for k, w in last.items() if w not in ('OK', 'CHANGED') and not os.path.exists(src + '/' + k)]
        if any(x[0] not in ('SHRUNK', 'HALF_COPIED') and os.path.exists(src + '/' + x[2]) for x in big) or (not big and not miss): trouble.append('code %s at the end: %s' % (b.rc, big))
        else: print('      (seed %d: code 1 because of %s %s)' % (seed, big, miss))
    left = [x for x in tree(dst) if 'exfatdoctor_partial' in x]
    if left and not any(x[0] in ('HALF_COPIED', 'half_left') for x in P): trouble.append('half copy left: %s' % left)
    if compare(src, dst, attrs=False) and not [x for x in P if x[2] == f]: trouble.append('not the same at the end, nothing said: %s' % compare(src, dst, attrs=False))
    print('seed %d: %s %s' % (seed, brief(b), '<<<<<< ' + ' | '.join(trouble) if trouble else ''), flush=True); return trouble
bad = []
for s in range(A, B):
    try:
        if life(s): bad.append(s)
        else:
            for r_, d_, f_ in os.walk(BASE + '/new/r34'):
                if '/s%d_' % s not in r_ + '/': continue
                for x_ in f_:
                    z = os.path.join(r_, x_)
                    if not os.path.islink(z) and os.path.getsize(z) > MB: os.chflags(z, 0); os.chmod(z, 0o644); os.truncate(z, 0)
    except Exception as e: print('seed %d: script error %r line %s' % (s, e, sys.exc_info()[2].tb_next and sys.exc_info()[2].tb_next.tb_lineno), flush=True); bad.append(-s)
print('seeds with trouble:', bad, 'of', B - A, time.strftime('%H:%M:%S'))
