# One fault at one place in a whole "copy --verify", then the same command again without a fault.  What must always hold:
#  1  rc 0  -> the copy is the same as the source, and nothing that was in DEST before is lost
#  2  rc 1  -> whatever is not the same is named in problems.tsv (capital kinds)
#  3  no crash, no hang;  4  the second run (no fault) ends with rc 0 and an identical copy
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
import concurrent.futures, itertools
MINE = {'Reel/clip2.mov': b'my own clip 2' * 1000, 'notes.txt': b'my own notes', 'Reel/Day 2': b'a file where the folder will be', 'Reel/link': b'a file where the link will be', 'other/kept.txt': b'nothing to do with it'}

def world(big=False):
    """the source, made once"""
    S = BASE + '/sweep/src_' + ('big' if big else 'small'); R = random.Random(77)
    if os.path.isdir(S): return S
    T = S + '.making'; os.makedirs(T)
    p = put(T, 'a.txt', b'hello\n' * 10); setx(p, 'com.example.note', b'note'); setx(p, 'com.apple.ResourceFork', b'F' * 5000); os.utime(p, (1.7e9, 1.7e9))
    put(T, 'notes.txt', b'notes from the disk'); put(T, 'Reel/clip1.mov', R.randbytes(300_000)); put(T, 'Reel/clip2.mov', R.randbytes(70_000)); put(T, 'Reel/empty.txt', b'')
    put(T, 'Reel/Day 2/c.mov', R.randbytes(40_000)); os.symlink('clip1.mov', T + '/Reel/link'); os.makedirs(T + '/Empty folder')
    put(T, '.Trashes/501/deleted.mov', R.randbytes(9_000)); put(T, '.Spotlight-V100/x', b'x')
    p = put(T, 'Reel/locked.txt', b'locked'); os.chflags(p, stat.UF_IMMUTABLE); put(T, '.hidden', b'h')
    if big: put(T, 'Reel/film.mov', R.randbytes(33 * MB + 12_345))
    for d in ('Empty folder', 'Reel/Day 2', 'Reel'): os.utime(T + '/' + d, (1.69e9, 1.69e9))
    os.rename(T, S)
    return S

def one(name, n, S, fx=None, out=None, mine=True, timeout=120, second=True, base=None, pre=None, exe=None, expect=()):
    W = '%s/%s/%05d' % (base or BASE + '/sweep', name, n); os.makedirs(W); dst, log = W + '/dst', W + '/log'
    if mine:
        for k, v in MINE.items(): put(dst, k, v, 1_600_000_000)
    roots = dict(src=S, dst=dst, log=log); bad = []
    if pre: pre(W, S, dst, log)
    r = run(copy_args(S, dst, log), env_for(fx, out, roots, W + '/fx.log'), timeout=timeout, exe=exe)
    fired = [l.strip() for l in lines(W + '/fx.log') if 'FIRED' in l or 'PULLED' in l][:4]
    def lost():
        if not mine: return []
        have = set()
        for rel, st in items(dst).items():
            if stat.S_ISREG(st.st_mode) and st.st_size < 20_000: have.add(get(dst + '/' + rel))
        return [k for k, v in MINE.items() if v not in have]
    diff = compare(S, dst); P = problems(log); named = {p[2] for p in P if p[0][:1].isupper()}; notes = {p[2] for p in P if not p[0][:1].isupper()}
    if r.hung: bad.append('HUNG')
    if r.rc < 0 and not r.hung and r.rc not in expect: bad.append('CRASH %d' % r.rc)
    if r.rc == 0 and diff:
        hard = [d for d in diff if d[0] not in ('DIRDATE',)]
        bad.append('RC0_BUT %s%s' % (hard or diff, ' (noted)' if all(d[1] in notes for d in diff) else ' (NOT EVEN NOTED)'))
    if r.rc == 1:
        un = [d for d in diff if not any(d[1] == q or d[1].startswith(q + '/') for q in named) and d[0] != 'DIRDATE']
        if un: bad.append('RC1_UNNAMED %s%s' % (un, ' (noted)' if all(d[1] in notes for d in un) else ' (NOT EVEN NOTED)'))
        v = r.last('verified')
        if not diff: bad.append('FALSE_ALARM %s' % [p for p in P if p[0][:1].isupper()][:3] + (' verify %s' % {k: v.get(k) for k in VK if v.get(k)} if v else ''))
    l = lost()
    if l: bad.append('LOST %s' % l)
    if r.rc == 2 and fired: pass
    r2 = None
    if second:
        r2 = run(copy_args(S, dst, log), env_for(roots=roots), timeout=timeout, exe=exe); d2 = compare(S, dst); d2 = [d for d in d2 if d[0] != 'DIRDATE']
        if r2.hung: bad.append('2ND_HUNG')
        if r2.rc != 0: bad.append('2ND_RC%s %s %s' % (r2.rc, problems(log)[:2], r2.err[:200]))
        if d2: bad.append('2ND_DIFF %s' % d2)
        l = lost()
        if l: bad.append('2ND_LOST %s' % l)
    dd = [d for d in (compare(S, dst) if second else diff) if d[0] == 'DIRDATE']
    if dd: bad.append('(dirdate %s)' % [d[1] for d in dd])
    rec = dict(n=n, fx=fx, out=out, rc=r.rc, secs=round(r.secs, 2), rc2=r2.rc if r2 else None, fired=fired, bad=bad, fatal=[m for m in r.logs() if 'FATAL' in m][:1], err=r.err[:300])
    if not bad:                                             # what went well gives its room back
        for p_, st in items(dst).items():
            if stat.S_ISREG(st.st_mode) and st.st_size > 1_000_000:
                try: os.chflags(dst + '/' + p_, 0); os.truncate(dst + '/' + p_, 0)
                except OSError: pass
    return rec

def sweep(name, S, jobs, par=20, show=40, **kw):
    """jobs: list of (fx, out)"""
    k = 1
    while os.path.exists('%s/sweep/%s_%d' % (BASE, name, k)): k += 1
    name = '%s_%d' % (name, k); t0 = time.time(); res = []
    with concurrent.futures.ThreadPoolExecutor(par) as ex:
        for rec in ex.map(lambda a: one(name, a[0], S, a[1][0], a[1][1], **kw), enumerate(jobs, 1)): res.append(rec)
    with open('%s/sweep/%s.jsonl' % (BASE, name), 'w') as f:
        for r in res: f.write(json.dumps(r, ensure_ascii=False) + '\n')
    rcs = {}
    for r in res: rcs[r['rc']] = rcs.get(r['rc'], 0) + 1
    print('=== %s: %d runs in %.0f s, exit codes %s, fault fired in %d, longest %.0f s' % (name, len(res), time.time() - t0, rcs, sum(bool(r['fired']) for r in res), max(r['secs'] for r in res)))
    groups = {}
    for r in res:
        for b in r['bad']: groups.setdefault(b, []).append(r)
    for b, rs in sorted(groups.items(), key=lambda x: (x[0].startswith('('), -len(x[1]))):
        print('  %4d x %s' % (len(rs), b[:400]))
        for r in rs[:2]: print('         e.g. #%d rc=%s rc2=%s %s %s | %s %s' % (r['n'], r['rc'], r['rc2'], r['fx'] or '', r['out'] or '', [x[-150:] for x in r['fired'][:1]], r['fatal']))
    return res
