import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# the copier (copy --verify) is killed at random moments again and again, with large files; at the end everything is compared.  argv: signal, trials, seed
SIG, TRIALS, SEED = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
S = BASE + '/new/n20_src'; R = random.Random(20)
if not os.path.isdir(S):
    T = S + '.making'
    for n, mb in (('Reel 1/A001.mov', 130), ('Reel 1/A002.mov', 70), ('Reel 2/B001.mov', 40), ('C.mov', 33)): put(T, n, R.randbytes(mb * MB + R.randrange(1, 5 * MB)))
    for i in range(60): put(T, 'Photos/p%02d.jpg' % i, R.randbytes(R.randrange(1, 900_000)))
    p = put(T, 'Photos/with tags.txt', b'x' * 1000); setx(p, 'com.apple.metadata:_kMDItemUserTags', b'Red'); os.utime(p, (1.7e9, 1.7e9)); os.symlink('../C.mov', T + '/Photos/link'); os.rename(T, S)
lock = threading.Lock(); out = []
def trial(t):
    r_ = random.Random(SEED * 1000 + t)
    with lock: W = newdir('n20')
    dst, log = W + '/dst', W + '/log'; put(dst, 'Reel 1/A001.mov', b'something of mine'); kills = []; phases = {}
    while True:
        d = r_.choice([0, 5, 15, 30]); last = len(kills) >= 9
        roots = dict(src=S, dst=dst, log=log); e = env_for('op=pread,root=src,err=0,delay=%d' % d if d and not last else None, roots=roots); t0 = time.time()
        p = start(copy_args(S, dst, log), e)
        if not last:
            time.sleep(r_.uniform(0.02, r_.choice([0.4, 1.5, 4.0])))
            if p.poll() is None: p.send_signal(SIG)
        r = finish(p, t0)
        ph = 'verify' if r.last('copied') else 'copy'
        if r.rc == -SIG or r.rc == 3: kills.append(round(r.secs, 2)); phases[ph] = phases.get(ph, 0) + 1
        elif r.rc == 0 and not last and len(kills) < 3: kills.append(0)      # was ready before: the next one starts with a finished copy
        else: break
    res = [m for m in r.logs() if 'resum' in m or 'not as it was' in m or 'does not belong' in m]
    df = compare(S, dst); mine = [f for f in tree(dst) if get(dst + '/' + f) == b'something of mine'] if len(tree(dst)) < 500 else []
    left = [f for f in tree(dst) if 'partial' in f or '(' in f]
    v = run(['verify', dst, '--log', log, '--fresh', '--progress-json'], env_for())
    ok = r.rc == 0 and not df and mine == ['Reel 1/A001 (原来就在这里的 1).mov'] and v.rc == 0 and v.last('verified').get('ok') == 66
    with lock: out.append((ok, len(kills))); print('trial %2d: %2d interruptions %s, last run %s | same as the source: %s | my file: %s | other leftovers: %s | fresh verify rc=%d ok=%s%s' % (t, len(kills), phases, brief(r)[:150], not df, mine, [x for x in left if x not in mine], v.rc, v.last('verified').get('ok'), '' if ok else '   <<<<<< %s %s' % (df[:5], W))); sys.stdout.flush()
import concurrent.futures
with concurrent.futures.ThreadPoolExecutor(6) as ex: list(ex.map(trial, range(TRIALS)))
print('signal %d: %d trials, %d interruptions, %d trials not as they should be' % (SIG, len(out), sum(k for _, k in out), sum(not o for o, _ in out)))
