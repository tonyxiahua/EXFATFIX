import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# n52_random_listing.py [FIRST LAST PARALLEL]: a disk that gets worse while it is copied: items that cannot be read, and names that the listing
# of a later pass (or a later run) lacks.  Whatever was listed at least once and is not in the copy has to be said, and the exit code is 1.
# At the end the disk is fine again: everything is copied, nothing is said.
import concurrent.futures as cf
a = [int(x) for x in sys.argv[1:4]] or [1, 40, 8]
if len(a) < 3: a.append(8)
def life(seed):
    R = random.Random(seed); W = newdir('n52'); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log); out = []
    dirs = ['Reel', 'Reel/Day 2', 'Card', 'Card/Sub/Deep'][:R.randint(1, 4)]; files = []
    for i in range(R.randint(3, 11)):
        rel = '%s/c%02d.mov' % (R.choice(dirs), i); files.append(rel)
        put(src, rel, R.randbytes(R.choice([1, 700, 5000, 5000, 300_000, 9_000_000 if R.random() < .3 else 4096])), mtime=1_700_000_000 + i)
    alldirs = sorted({d for r, ds, _ in os.walk(src) for d in [os.path.relpath(os.path.join(r, x), src) for x in ds]})
    def kids(d): return sorted(os.listdir(src + '/' + d))
    for turn in range(R.randint(1, 3)):
        fx = []; hidden = set()
        for _ in range(R.randint(1, 4)):
            k = R.random(); f = R.choice(files); d = R.choice(alldirs); once = ',count=%d' % R.randint(1, 9) if R.random() < .4 else ''
            if k < .3: fx.append('op=open,path=/src/%s,err=5%s' % (f, once))
            elif k < .4: fx.append('op=pread,path=/src/%s,err=5%s' % (f, once))
            elif k < .5: fx.append('op=lstat,path=/src/%s,err=5%s' % (f, once))
            elif k < .6: fx.append('op=opendir,ends=/src/%s,err=5%s' % (d, once))
            else:
                x = R.choice(kids(d)) if R.random() < .4 else None
                if x is None: d, x = f.rsplit('/', 1)                        # often the very file that has a fault
                first = R.choice([0, 1, 1, 1, 2]); fx.append('op=readdir,ends=/src/%s,hide=%s,skip=%d' % (d, x, first * (len(kids(d)) + 3) + (1 if first else 0)))
                if first == 0: hidden.add(d + '/' + x)                       # never listed in this run: nobody can know
                fx[-1:] = [fx[-1]] + (['op=open,path=/src/%s,err=5' % (d + '/' + x)] if R.random() < .5 and (d + '/' + x) in files else [])
        r = run(copy_args(src, dst, log), env_for(';'.join(fx), roots=roots, log=W + '/fx%d.log' % turn)); P = problems(log); bad = {p[2] for p in P if p[0][:1].isupper()}
        def said(rel): return '.' in bad or any(rel == b or rel.startswith(b + '/') for b in bad)
        lacking = []
        for f in files:
            d = dst + '/' + f
            if not (os.path.isfile(d) and sha(d) == sha(src + '/' + f)): lacking.append(f)
        silent = [f for f in lacking if not said(f) and not any(f == h or f.startswith(h + '/') for h in hidden)]
        if r.rc not in (0, 1) or silent or (r.rc == 0) != (not bad): out.append('turn %d rc=%s SILENT %s | said %s | faults %s' % (turn, r.rc, silent, sorted(bad), fx))
        wrong = [b for b in bad if b in files and b not in lacking]
        if wrong: out.append('turn %d (only odd) said although it is in the copy: %s | %s | %s' % (turn, wrong, [p[:3] for p in P if p[2] in wrong], fx))
    r = run(copy_args(src, dst, log)); P = [p for p in problems(log) if p[0] != 'same_disk']; left = [p for p in P if p[0][:1].isupper()]; c = [x for x in compare(src, dst) if x[0] != 'DIRDATE']
    if r.rc != 0 or c or left: out.append('healthy at the end: rc=%s differences %s problems %s' % (r.rc, c, left))
    halves = [x for x in tree(dst) if 'partial' in x]
    if halves: out.append('left over: %s' % halves)
    return W[-7:], seed, out
n = bad = 0
with cf.ThreadPoolExecutor(a[2]) as ex:
    for w, seed, out in ex.map(life, range(a[0], a[1] + 1)):
        n += 1
        if out: bad += any('only odd' not in o for o in out); print('seed', seed, w); [print('    ', o[:700]) for o in out]
print(n, 'lives,', bad, 'with something wrong')
