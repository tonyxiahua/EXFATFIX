# machine.py - random episodes with exfat-doctor copy / verify.  usage:
#   machine.py play FIRST LAST PAR [profile]     plays the seeds FIRST..LAST-1, PAR at a time; failures go to out/fail_*.json
#   machine.py replay FILE                        plays the recorded steps again
#   machine.py shrink FILE                        makes them fewer while the same thing still goes wrong
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import concurrent.futures, itertools, multiprocessing, traceback
_uniq = itertools.count()
exec(open((_EXFAT_STRESS_HOME + '/machine/world.py')).read())
OUT = M + '/out'; MNT = S + '/vol'
B0 = 1_700_000_000; G = 10**9
SMALL = [0, 0, 1, 5, 63, 64, 65, 200, 255, 256, 257, 700, 700, 4096, 8191, 8192, 8193, 10000, 20000, 32767]
BIG = [32768, 32769, 36000, 40960, 50001, 65536, 70000, 81920, 100000, 140000]
NAMES = ['A001.mov', 'A002.mov', 'B001.MOV', 'Clip.mov', 'clip 2.mov', 'notes.txt', 'run.command', 'prog', 'été.txt', 'été 2.txt', '한글.txt', '\U0001F600.bin',
         'a\tb.txt', 'back\\slash.txt', 'new\nline.txt', 'x (exfat-dup-2).txt', 'Clip (原来就在这里的 1).mov', '.hidden', 'trail ', 'dot.', 'Größe.txt', 'no ext', 'a:b.txt',
         'L' * 251 + '.mov', 'é' * 120 + '.txt', '100%.txt', 'q?*<>|".txt', 'x.tar.gz', '-dash', '~$doc.docx']
DIRS = ['DCIM', 'DCIM/100CANON', 'Reel 1', 'Reel 2', 'été dir', 'a/b/c/d/e/f/g/h', 'Empty', 'Empty 2/inner', 'Reel 1/PRIVATE/M4ROOT', 'dir.mov', 'W' * 200]


def ns(R, t): return t * G + R.choice([0, 0, 0, 123456789, 500000000])


class Gen:
    """invents the steps, looking at how the world is now"""
    def __init__(self, seed, prof):
        self.R = R = random.Random(seed); self.seed = seed; self.prof = prof; self.n = 0
        self.c = dict(sv=MNT + '/' + R.choice(['sA', 'sA', 'sA', 'sX']), dv=MNT + '/' + R.choice(['dA', 'dH']), exe='mini', T=0.1, fake=R.choice(['', 'exfat']), seed=seed, prof=prof)
        if prof == 'real': self.c.update(exe='real', T=1)
        self.fl = R.random() < .8; self.faults = {'calm': 0, 'real': .4, 'old': 0, 'dmg': .9}.get(prof, .65); self.nold = self.R.choice([1, 1, 2]) if prof == 'old' else 0
        self.spots = []

    def data(self, big=None):
        R = self.R; self.n += 1
        if big is None: big = R.random() < (.28 if self.c['exe'] == 'mini' else 0)
        return [self.seed * 1000 + self.n, R.choice(BIG if big else SMALL), R.choice('rrrrz0' if R.random() < .3 else 'r')]

    def date(self):
        R = self.R
        if R.random() < .04: return R.choice([0, 1000, 300_000_000, 2_600_000_000, 4_400_000_000, 1]) * G
        return ns(R, B0 - R.randrange(0, 60_000_000))

    def attrs(self, p):
        R = self.R; x = {}
        if R.random() < .2: x['com.apple.metadata:_kMDItemUserTags'] = [self.n * 3 + 1, R.choice([5, 60]), 'r']
        if R.random() < .06: x['com.apple.ResourceFork'] = [self.n * 3 + 2, R.choice([1, 300, 5000]), 'r']
        if R.random() < .05: x['user.big'] = [self.n, R.choice([0, 1, 3000]), 'r']
        return x

    def tree(self):
        R = self.R; out = []; used = set()
        ds = R.sample(DIRS, R.randrange(1, 6)); cs = self.c['sv'].endswith('sX')
        fld = lambda p: p.casefold() if not cs else p
        for d in ds: out.append(dict(op='s_dir', p=d)); used.add(fld(d))
        ds = [''] + ds + [up(d) for d in ds if '/' in d]
        free = lambda p: fld(p) not in used
        for _ in range(R.randrange(3, 13)):
            d = R.choice(ds); n = R.choice(NAMES); p = d + '/' + n if d else n
            if not free(p): continue
            used.add(fld(p)); m = self.date(); b = max(m - R.choice([0, 0, 1, 100, 86400, 9_000_000]) * G, 0); x = self.attrs(p)
            out.append(dict(op='s_put', p=p, c=self.data(), m=m, b=b, x=x, fl=R.choice([0] * 14 + [LOCKED, HIDDEN]) if self.fl else 0))
            if (self.c['fake'] and (x or R.random() < .1)) or R.random() < .03:
                q = (d + '/' if d else '') + '._' + n
                if free(q) and len(os.fsencode(q)) < 250: used.add(fld(q)); out.append(dict(op='s_put', p=q, c=[self.n, 120, 'r'], m=m, b=b))
            if cs and R.random() < .25 and n.lower() != n.upper():
                q = (d + '/' if d else '') + R.choice([n.upper(), n.lower(), n.swapcase()])
                if free(q): used.add(q); out.append(dict(op='s_put', p=q, c=self.data(), m=R.choice([m, self.date()]), b=b))
        if R.random() < .6:              # a camera's numbers: the same size and date
            d = R.choice(ds); k = R.randrange(3, 6); big = R.random() < .2; sz = R.choice(BIG if big else [700, 4096, 9000]); m = self.date(); kind = R.random()
            for i in range(k):
                p = (d + '/' if d else '') + 'IMG_%04d.JPG' % (i + 1); self.n += 1
                if not free(p): continue
                used.add(fld(p)); mm = m + (0 if kind < .5 else i * G); out.append(dict(op='s_put', p=p, c=[self.seed * 1000 + self.n, sz, 'r'], m=mm, b=mm if kind < .8 else m))
        for _ in range(R.choice([0, 0, 1, 2])):
            d = R.choice(ds); p = (d + '/' if d else '') + R.choice(['link', 'link 2', 'alias.mov'])
            if free(p): used.add(fld(p)); out.append(dict(op='s_link', p=p, to=R.choice(['A001.mov', '../nowhere', '/tmp', 'DCIM', 'é']), m=(B0 - R.randrange(0, 60_000_000)) * G))
        for d in set(ds[1:]):
            if R.random() < .15 and free((d and d + '/') + '.DS_Store'): out.append(dict(op='s_put', p=d + '/.DS_Store', c=self.data(False), m=self.date()))
        if R.random() < .1:
            for q in ('.Trashes/501/old.mov', '.Trashes/501/.DS_Store'): out.append(dict(op='s_put', p=q, c=self.data(False), m=self.date()))
        if R.random() < .1: out.append(dict(op='s_put', p='.fseventsd/fseventsd-uuid', c=self.data(False), m=self.date()))
        for d in sorted(set(ds[1:]), key=lambda x: -x.count('/')):
            if R.random() < .6:
                m = self.date(); x = {k: v for k, v in self.attrs(d).items() if 'Fork' not in k} if not self.c['fake'] else {}
                out.append(dict(op='s_dress', p=d, m=m, b=max(m - R.choice([0, 5, 86400]) * G, 0), x=x, fl=R.choice([0] * 12 + [LOCKED, HIDDEN]) if self.fl else 0))
        # what is in the place of the copy already
        if R.random() < .3:
            fs = [o['p'] for o in out if o['op'] == 's_put' and not o['p'].startswith('.')]
            for p in R.sample(fs, min(len(fs), R.randrange(1, 4))):
                k = R.random(); o = next(x for x in out if x.get('p') == p)
                if k < .4: out.append(dict(op='d_put', p=p, c=self.data(False), m=self.date()))
                elif k < .55: out.append(dict(op='d_put', p=p, c=o['c'], m=self.date()))            # the same, copied by hand
                elif k < .65: out.append(dict(op='d_dir', p=p)); out.append(dict(op='d_put', p=p + '/inside.txt', c=self.data(False), m=self.date()))
                elif k < .75: out.append(dict(op='d_link', p=p, to='somewhere', m=self.date() // G * G))
                elif k < .85 and '/' in p: out.append(dict(op='d_put', p=up(p), c=self.data(False), m=self.date()))
                else: out.append(dict(op='d_put', p=p, c=[o['c'][0], o['c'][1] // 2, o['c'][2]], m=o['m']))      # an earlier copy that broke off
        return out

    # --- changes

    def files(self, d, names=True): return [p for p, i in d.items() if i.k == 'file' and PART not in p and not p.startswith(('.fsev', '.Trashes'))]

    def change_source(self, w):
        R = self.R; s = scan(w.src, w.blobs); fs = self.files(s); ds = [p for p, i in s.items() if i.k == 'dir' and not p.startswith('.')]
        if not fs: return [dict(op='s_put', p='again.txt', c=self.data(), m=self.date())]
        p = R.choice(fs); i = s[p]; new = lambda: max(i.m + R.choice([1, 2, 60, 3600, 86400, 900, 7_000_000]) * G, 0); k = R.random(); d = up(p)
        if not self.c['fake'] and R.random() < .1: new = lambda: i.m // G * G + (i.m % G + 300000000) % G      # within the same second
        size = lambda: R.choice([i.size, i.size, i.size + 100, max(i.size - 50, 0), None])
        def c():
            x = self.data(); z = size()
            if z is not None: x[1] = z
            return x
        free = lambda q: q not in s and not any(q.casefold() == a.casefold() for a in s)
        if k < .16: return [dict(op='s_edit', p=p, c=c(), m=new())]
        if k < .24: return [dict(op='s_save', p=p, c=c(), m=new())]
        if k < .32:                      # another file has taken the name (a card that counts anew)
            same = R.random() < .4; m = i.m if same else R.choice([new(), i.m - 5000 * G]); b = max(i.b, 0) + R.choice([3600, 86400, 50, 900] if not self.c['fake'] else [7, 50, 100_001, 3607]) * G
            x = c(); x[1] = i.size if same else x[1]
            return [dict(op='s_save', p=p, c=x, m=m, b=b)]
        if k < .40:
            q = R.choice([d + '/' if d else '', R.choice(ds) + '/' if ds else '']) + R.choice(NAMES + ['renamed.mov', base(p).swapcase(), base(p) + '.bak'])
            return [dict(op='s_mv', a=p, b=q)]
        if k < .45 and ds: a = R.choice(ds); return [dict(op='s_mv', a=a, b=R.choice([a + ' new', a.swapcase(), up(a) + '/moved' if '/' in a else 'moved', R.choice(ds) + '/' + base(a)]))]
        if k < .50: return [dict(op='s_swap', a=p, b=R.choice(fs))]
        if k < .60:
            q = sorted(x for x in fs if 'IMG_' in x)
            if len(q) > 2: return [dict(op='s_shift', ps=q, up=R.choice([0, 1]), rm=R.choice([0, 1]))]
            return [dict(op='s_swap', a=p, b=R.choice(fs))]
        if k < .68: return [dict(op='s_rm', p=R.choice([p, p, R.choice(ds) if ds else p]))]
        if k < .72: return [dict(op='s_edit', p=p, c=[0, 0, 'r'], m=R.choice([i.m, new()]))]                       # emptied
        if k < .77: return [dict(op='s_cut', p=p, n=R.choice([0, i.size // 2, max(i.size - 1, 0), 64]))]          # cut short, the old date
        if k < .80: return [dict(op='s_touch', p=p, m=new())]
        if k < .84: return [dict(op='s_x', p=p, n='com.apple.metadata:_kMDItemUserTags', v=R.choice([None, [self.n + 7, 30, 'r']]))] if not self.c['fake'] else []
        if k < .87: return [dict(op='s_fl', p=p, fl=R.choice([0, LOCKED, HIDDEN]))]
        if k < .93:
            q = (R.choice(ds) + '/' if ds and R.random() < .7 else '') + R.choice(NAMES + ['new 1.mov', 'new 2.mov']); m = self.date()
            return [dict(op='s_put', p=q, c=self.data(), m=m, b=m, x=self.attrs(q) if not self.c['fake'] else {})]
        if k < .96: return [dict(op='s_rm', p=p), dict(op='s_dir', p=p), dict(op='s_put', p=p + '/in it.txt', c=self.data(False), m=self.date())]
        if ds: a = R.choice(ds); return [dict(op='s_rm', p=a), dict(op='s_put', p=a, c=self.data(), m=self.date())]
        return []

    def change_copy(self, w):
        R = self.R; d = scan(w.dst, w.blobs); fs = self.files(d); ds = [p for p, i in d.items() if i.k == 'dir']; now = (B0 + R.randrange(1, 9_000_000)) * G
        k = R.random()
        if k < .06: return [dict(op='copy_mv', to='dst%d' % R.randrange(2, 9), log=R.choice([None, 'log%d' % R.randrange(2, 9)]))]
        if k < .09: return [dict(op='copy_dup', to='dup%d' % R.randrange(2, 9))]
        if k < .16: return [dict(op='cut_list', f=R.choice(['copy.manifest.tsv'] * 3 + ['copy_verify.verified.tsv', 'copy.errors.tsv', 'copy.log']), n=R.choice([1, 5, 40, 200, 900]))]
        if not fs: return []
        p = R.choice(fs); i = d[p]
        if k < .30: return [dict(op=R.choice(['d_edit', 'd_save']), p=p, c=(lambda x: [x[0], R.choice([i.size, i.size + 9, i.size // 2, x[1]]), 'r'])(self.data(False)), m=now)]
        if k < .40: return [dict(op='d_rm', p=R.choice([p, p, p, R.choice(ds) if ds else p]))]
        if k < .50: return [dict(op='d_mv', a=p, b=R.choice([up(p) + '/' if up(p) else '', R.choice(ds) + '/' if ds else '']) + R.choice(['mine ' + base(p), base(p).swapcase(), 'A001.mov', 'other.mov'])[-120:])]
        if k < .54 and ds: a = R.choice(ds); return [dict(op='d_mv', a=a, b=a + ' mine')]
        if k < .58: return [dict(op='d_swap', a=p, b=R.choice(fs))]
        if k < .66: return [dict(op='d_flip', p=p, at=R.randrange(0, 99999))] if i.size else []
        if k < .72: return [dict(op='d_hole', p=p, at=i.size // 64 // 3 * 64, n=R.choice([64, 4096, 99999]))] if i.size > 300 else []
        if k < .78: return [dict(op='d_cut', p=p, n=R.choice([0, i.size // 2]))]
        if k < .82: return [dict(op='d_fl', p=R.choice([p, R.choice(ds) if ds else p]), fl=R.choice([LOCKED, HIDDEN, 0]))]
        if k < .85: return [dict(op='d_touch', p=p, m=now)]
        if k < .88: return [dict(op='d_x', p=p, n='com.apple.metadata:_kMDItemUserTags', v=R.choice([None, [self.n + 9, 33, 'r']]))]
        if k < .94:                       # something of the person in the copy
            s = scan(w.src, w.blobs); q = R.choice(self.files(s) + ['mine.txt', 'Reel 1/mine.txt'])
            return [dict(op='d_put', p=q, c=self.data(False), m=now)]
        return [dict(op='d_put', p=(R.choice(ds) + '/' if ds else '') + '.DS_Store', c=self.data(False), m=now)]

    # --- faults

    def skip(self, top=300): return int(2.718281828 ** self.R.uniform(0, 5.7 if top == 300 else 4)) - 1

    def fault(self, w):
        """(fx, out)"""
        R = self.R; fx, out = [], []; s = None; k = R.random()
        if self.prof == 'dmg':            # the source has bad spots all the time, and the disk of the copy has its moments
            if not self.spots or R.random() < .2:
                s = scan(w.src, w.blobs); fs = [p for p in self.files(s) if not set(base(p)) & set(',;=\n\t') and s[p].size > 60]
                for p in R.sample(fs, min(len(fs), R.choice([1, 2, 3]))):
                    a = R.randrange(0, s[p].size); self.spots.append('op=pread,root=src,ends=/src/%s,from=%d,to=%d,err=5' % (p, a, a + R.choice([1, 64, 300, 5000])))
            fx = list(self.spots) if R.random() < .85 else []
            for _ in range(R.choice([0, 1, 1, 2])):
                if R.random() < .2: out.append('root=dst,nth=%d,stale=0,gone=%g,cached=0,statok=1' % (self.skip() + 3, R.choice([.1, .5]))); break
                op = R.choice(['pread'] * 6 + ['open', 'open', 'lstat', 'readlink', 'fstat', 'getxattr', 'rename', 'close', 'fsync'])
                fx.append('op=%s,root=dst,skip=%d,count=%d,err=%d' % (op, self.skip(99), R.choice([1, 1, 2, 5]), R.choice([5, 5, 6, 60, 35])))
            return fx, out
        if self.spots and R.random() < .8: fx += self.spots
        for _ in range(R.choice([1, 1, 2])):
            k = R.random()
            if k < .33:                   # a read of something on the source
                op = R.choice(['pread', 'pread', 'open', 'opendir', 'readdir', 'lstat', 'lstat', 'fstat', 'readlink', 'statfs', 'listxattr', 'getxattr', '*'])
                fx.append('op=%s,root=src,skip=%d,count=%d,err=%d' % (op, self.skip(99 if op != '*' else 300), R.choice([1, 1, 2, 3, 5, 9]), R.choice([5, 5, 5, 5, 6, 60, 4, 35, 2 if op != 'statfs' else 5])))
            elif k < .45:                 # bad for ever: a spot in a file, a file, a folder
                s = s or scan(w.src, w.blobs); safe = [p for p in s if not set(base(p)) & set(',;=') and s[p].k in ('file', 'dir')]
                if not safe: continue
                p = R.choice(safe); e = p
                if s[p].k == 'dir': r = 'op=%s,root=src,ends=/src/%s,err=5' % (R.choice(['opendir', 'readdir', 'lstat']), e) + (',skip=%d' % R.randrange(0, 4) if R.random() < .5 else '')
                else:
                    a = R.randrange(0, max(s[p].size, 1)); n = R.choice([1, 64, 300, 5000, 70000, 10**6])
                    r = R.choice(['op=pread,root=src,ends=/src/%s,from=%d,to=%d,err=5' % (e, a, a + n)] * 4 + ['op=open,root=src,ends=/src/%s,err=%d' % (e, R.choice([5, 1, 2])), 'op=lstat,root=src,ends=/src/%s,err=5' % e, 'op=listxattr,root=src,ends=/src/%s,err=5' % e, 'op=getxattr,root=src,ends=/src/%s,err=5' % e])
                if not all(32 <= ord(ch) for ch in r): continue
                fx.append(r)
                if R.random() < .6: self.spots = [r]
            elif k < .50: fx.append('op=pread,root=src,skip=%d,count=1,short=%d' % (self.skip(99), R.choice([1, 100, 4096])))
            elif k < .64:                 # the disk is pulled out
                out.append('root=src,nth=%d,stale=%g,gone=%g,cached=%d,statok=1' % (self.skip() + 3, R.choice([0, .05, .15]), R.choice([.1, .3, .7]), R.choice([0, 1])))
            elif k < .84:                 # the disk of the copy
                op = R.choice(['pwrite', 'pwrite', 'open', 'mkdir', 'rename', 'rename', 'fsync', 'ftruncate', 'close', 'lstat', 'setxattr', 'setattrlist', 'lchflags', 'chmod', 'symlink', 'unlink', 'pread', 'fstat'])
                e = R.choice([5, 5, 28, 13, 1, 35, 4] if op not in ('lstat', 'fstat') else [5, 35])
                if op == 'pwrite' and R.random() < .3: fx.append('op=pwrite,root=dst,skip=%d,count=1,short=%d' % (self.skip(99), R.choice([1, 100])))
                elif op == 'pwrite' and R.random() < .3: fx.append('op=pwrite,root=dst,skip=%d,err=28' % self.skip(99))
                elif op == 'close' and R.random() < .5: fx.append('op=close,root=dst,skip=%d,count=1,cut=%d,err=%d' % (self.skip(99), R.choice([0, 64, 1000]), R.choice([5, 28])))
                else: fx.append('op=%s,root=dst,skip=%d,count=%d,err=%d' % (op, self.skip(99), R.choice([1, 1, 2, 5, -1]), e))
            elif k < .88: out.append('root=dst,nth=%d,stale=0,gone=%g,cached=0,statok=1' % (self.skip() + 3, R.choice([.1, .5])))
            else: fx.append('op=%s,root=log,skip=%d,count=%d,err=%d' % (R.choice(['write', 'write', 'open', 'pwrite', 'rename', 'pread', 'unlink', '*']), self.skip(99), R.choice([1, 1, 2, -1]), R.choice([5, 28, 13])))
        return fx, out

    def kill(self):
        R = self.R; r = R.choice(['dst', 'dst', 'dst', 'log', 'log', 'src', 'src']); n = self.skip() + 1
        return 'op=*,root=%s,nth=%d,count=1,%s,err=0' % (r, n, R.choice(['sig=9', 'sig=9', 'sigafter=9', 'sig=15']))

    def a_run(self, w):
        R = self.R; o = dict(op='copy', verify=int(R.random() < .65)) if R.random() < .82 or not w.hist else dict(op='verify', fresh=int(R.random() < .3)); fx, out = [], []
        if R.random() < self.faults: fx, out = self.fault(w)
        if self.faults and R.random() < (.25 if self.prof != 'dmg' else .08): fx.append(self.kill())
        if self.nold and o['op'] == 'copy': self.nold -= 1; o['exe'] = 'old'; o['verify'] = 0
        elif self.nold: o = dict(op='copy', verify=0, exe='old'); self.nold -= 1
        if fx: o['fx'] = ';'.join(fx)
        if out: o['out'] = ';'.join(out)
        return o

    def steps(self, w):
        """gives one step after the other; the world is changed in between by whoever plays them"""
        R = self.R
        yield from self.tree()
        for k in range(R.randrange(3, 9)):
            yield self.a_run(w)
            if R.random() < .12: self.spots = []
            for _ in range(R.choice([0, 0, 1, 1, 2, 3])): yield from (self.change_source(w) if R.random() < .5 else self.change_copy(w))
        yield from FINAL


FINAL = [dict(op='copy', verify=1, end=1), dict(op='copy', verify=1, end=2), dict(op='copy', verify=1, end=3), dict(op='verify', end=4), dict(op='verify', fresh=1, end=5), dict(op='copy', verify=0, end=6)]


def at_end(w, o, r):
    """the runs without faults at the end: they have to come to rest, and to be right"""
    if o['end'] == 1: w.ends = []
    w.ends.append(r.rc)
    if o['end'] == 3 and r.rc != 0:
        caps = [p for p in Lists(w.log).problems if p[0][:1].isupper()]; s = scan(w.src, w.blobs); known = [p for p in caps if p[2] not in s or p[0] == 'SHRUNK' or p[0] == 'EMPTY_SOURCE' or p[0] == 'DAMAGED' and s[p[2]].size == 0 or s[p[2]].k == 'dir']
        v = r.last('verified'); ls = Lists(w.log); wr = [q for q, st in ls.verified.items() if st in ('MISSING', 'SIZE_DIFF', 'MISMATCH')]; src = {norm(x['d']) for a, x in ls.last.items() if a in s and (s[a].k == 'link' or s[a].size)}
        if r.rc == 1 and not caps and v.get('problems') and v.get('problems') == len(wr) and not any(norm(q) in src for q in wr): w.stuck = ['K1-missing-both' if v['problems'] == v['missing'] else 'K2-wrong-and-no-source']
        elif r.rc == 1 and not caps and v.get('damaged') and not v.get('problems') and all(base(x['d']) == '.DS_Store' for x in ls.last.values() if x['s'] == 'DAMAGED'): w.stuck = ['M5-damaged-DS_Store']
        elif r.rc != 1 or len(known) != len(caps) or not caps: w.say('never-good', (w.ends, caps[:4], r.last('verified')))
        else: w.stuck = [p[0] for p in caps]


def play(steps, conf, stop_at_first=False, every=None):
    w = World(conf); done = []; w.stuck = []
    w.silent_errors = None
    for o in steps:
        if o['op'] in ('copy', 'verify'):
            r = w.run(o); done.append(o)
            if o.get('end'): at_end(w, o, r)
            if every: every(w, o, r)
        elif w.do(o): done.append(o)
        if stop_at_first and w.bad: break
    return w, done


def one(a):
    seed, prof = a; t = time.time()
    try:
        g = Gen(seed, prof); g.c['name'] = 'e%06d_%d' % (seed, os.getpid()); holder = []
        w = World(g.c); w.stuck = []; done = []
        for o in g.steps(w):
            if o['op'] in ('copy', 'verify'):
                r = w.run(o); done.append(o)
                if o.get('end'): at_end(w, o, r)
            elif w.do(o): done.append(o)
            if w.bad and not o.get('end'): break
            if w.bad and o.get('end') == 6: break
        res = dict(seed=seed, prof=prof, bad=w.bad, conf=g.c, steps=done, hist=[(h[1], h[2], h[3]) for h in w.hist], stuck=w.stuck + sorted(w.known), secs=round(time.time() - t, 1), samp=getattr(w, 'samp', None))
        if w.bad: json.dump(res, open('%s/fail_%s_%06d.json' % (OUT, prof, seed), 'w'), indent=1)
        return seed, w.bad, [h[1] for h in w.hist], w.stuck + sorted(w.known), res['secs']
    except Exception:
        return seed, [('ERROR-IN-TESTER', traceback.format_exc()[-1500:], 0)], [], [], 0


def replay(f, exe=None, quiet=False, steps=None, stop=False):
    j = json.load(open(f)) if isinstance(f, str) else f; c = dict(j['conf']); c['name'] = 'r%06d_%d_%d' % (j['seed'], os.getpid(), next(_uniq))
    for k in ('sv', 'dv'): c[k] = c[k].replace('/me_machine/mnt/', '/me_machine/vol/')
    if exe: c['exe'] = exe; c['T'] = 1 if exe == 'real' else .1
    w, done = play(steps if steps is not None else j['steps'], c, stop_at_first=stop)
    return w


def kinds(w): return {b[0] for b in w.bad}


def shrink(f, want=None):
    j = json.load(open(f)); want = want or j['bad'][0][0]; steps = j['steps']; n = 0
    # what comes after the run that went wrong first is of no interest
    def bad(st):
        nonlocal n; n += 1
        try: return want in kinds(replay(j, steps=st))
        except Exception as e: return False
    def par(cands):
        with concurrent.futures.ThreadPoolExecutor(6) as p: return list(p.map(_try, [(j, c, want) for c in cands]))
    if not any(par([steps] * 3)): return None
    size = max(len(steps) // 2, 1)
    while size >= 1:
        i = 0; progress = False
        while i < len(steps):
            cands = [steps[:k] + steps[k + size:] for k in range(i, min(i + 6 * size, len(steps)), size)]
            ok = par(cands)
            if any(ok): steps = cands[ok.index(True)]; progress = True
            else: i += 6 * size
        if size == 1 and not progress: break
        size = size // 2 if size > 1 else (1 if progress else 0)
    # simpler steps
    again = True
    while again:
        again = False; cands = []
        for i, o in enumerate(steps):
            for k in ('x', 'fl', 'b', 'verify', 'out'):
                if o.get(k): q = {a: b for a, b in o.items() if a != k}; cands.append(steps[:i] + [q] + steps[i + 1:])
            if o.get('fx') and ';' in o['fx']:
                for z in o['fx'].split(';'): cands.append(steps[:i] + [dict(o, fx=';'.join(y for y in o['fx'].split(';') if y != z))] + steps[i + 1:])
            elif o.get('fx'): cands.append(steps[:i] + [{a: b for a, b in o.items() if a != 'fx'}] + steps[i + 1:])
        for a in range(0, len(cands), 6):
            ok = par(cands[a:a + 6])
            if any(ok): steps = cands[a + ok.index(True)]; again = True; break
    j['steps'] = steps; j['want'] = want; w = replay(j); j['bad'] = w.bad; j['hist'] = [(h[1], h[2], h[3]) for h in w.hist]
    g = f.replace('fail_', 'min_'); json.dump(j, open(g, 'w'), indent=1); return g, j


def _try(a):
    j, st, want = a
    try: return want in kinds(replay(j, steps=st))
    except Exception: return False


def show(j):
    print('%s seed %s  conf %s' % (j.get('want', ''), j['seed'], {k: v for k, v in j['conf'].items() if k in ('sv', 'dv', 'exe', 'fake')}))
    for o in j['steps']: print('   ', json.dumps(o, ensure_ascii=False))
    for b in j['bad'][:6]: print('  ->', b[0], '|', b[1][:900], '| run', b[2])
    print('   hist', j['hist'])


if __name__ == '__main__':
    os.nice(10); os.makedirs(OUT, exist_ok=True); cmd = sys.argv[1]
    if cmd == 'play':
        a, b, par, prof = int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), (sys.argv[5:] or ['mix'])[0]; t = time.time(); tot = {}; rcs = {}; stuck = {}; runs = 0; nbad = 0
        with multiprocessing.Pool(par, maxtasksperchild=50) as p:
            for seed, bad, h, st, secs in p.imap_unordered(one, [(x, prof) for x in range(a, b)]):
                runs += len(h); nbad += bool(bad)
                for x in h: rcs[x] = rcs.get(x, 0) + 1
                for x in st: stuck[x] = stuck.get(x, 0) + 1
                for k in {x[0] for x in bad}: tot[k] = tot.get(k, 0) + 1
                if bad: print('seed %d (%.0f s): %s' % (seed, secs, ' || '.join('%s: %s' % (x[0], x[1][:260]) for x in bad[:2]))); sys.stdout.flush()
        print('\n%s: episodes %d, runs %d, exit codes %s, %.0f s; episodes with something wrong %d: %s; stuck at the end with %s' % (prof, b - a, runs, rcs, time.time() - t, nbad, tot, stuck))
    elif cmd == 'replay':
        w = replay(sys.argv[2], exe=(sys.argv[3:] or [None])[0]); print('\n'.join('%s | %s | run %d' % x for x in w.bad) or 'nothing wrong'); print([(h[1], h[2], h[3]) for h in w.hist]); print(w.bs, w.bd)
    elif cmd == 'shrink':
        for f in sys.argv[2].split(','):
            g = shrink(f, (sys.argv[3:] or [None])[0])
            if g: show(g[1]); print(g[0])
            else: print(f, ': did not come again')
    elif cmd == 'show': show(json.load(open(sys.argv[2])))
