import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader/c.py')).read())
# Random lives of a source folder and its copy: things happen on the source, the person does things in the copy, runs are disturbed (killed, stopped, errors); at the end undisturbed runs.
# Checked after every run: nothing of the person's is lost; a complete copy of something that is not on the source any more is not lost; at the end code 0 and everything is there.
import ctypes, struct, plistlib
LIB = BASE + '/lib/libfx2.dylib'; EX = {} if 'plain' in sys.argv else {'FX_PRETEND_SRC': 'exfat'}; ZONE = 'zone' in sys.argv
A, B = int(sys.argv[1]), int(sys.argv[2]); MODE = 'copy' if 'copy' in sys.argv else ''; VERB = len(sys.argv) > 3 and sys.argv[3] == 'v'; BASEDIR = None if 'hfs' in sys.argv else SCR
TAG = 'com.apple.metadata:_kMDItemUserTags'
class AL(ctypes.Structure): _fields_ = [('n', ctypes.c_uint16), ('r', ctypes.c_uint16), ('c', ctypes.c_uint32), ('v', ctypes.c_uint32), ('d', ctypes.c_uint32), ('f', ctypes.c_uint32), ('k', ctypes.c_uint32)]
def settimes(p, bt, mt):
    a = AL(5, 0, 0x600, 0, 0, 0, 0); b = struct.pack('qqqq', int(bt), int(bt % 1 * 1e9), int(mt), int(mt % 1 * 1e9))
    if _libc.setattrlist(os.fsencode(p), ctypes.byref(a), b, len(b), 1) != 0: raise OSError(ctypes.get_errno(), p)
def unlock(p):
    s = os.lstat(p)
    if s.st_flags & stat.UF_IMMUTABLE: os.chflags(p, s.st_flags & ~stat.UF_IMMUTABLE)
def files(root, partial=False): return [f for f in tree(root) if (partial or 'rescue_partial' not in f) and not f.split('/')[-1].startswith('._')] if os.path.isdir(root) else []
def life(seed):
    R = random.Random(seed); W = newdir('p28/s%d' % seed, BASEDIR); src, dst, log = W + '/src', W + '/dst', W + '/log'; os.makedirs(src); bin = W + '/away'; os.makedirs(bin); roots = dict(src=src, dst=dst, log=log)
    say = []; zones = []; over = set(); cbin = W + '/person'; os.makedirs(cbin); T = [1_700_000_000.0]; nbin = [0]; mine = set(); touched = set(); known = {}; made = {}; trouble = []
    def note(*a): say.append(' '.join(str(x) for x in a)); VERB and print('     ', *a, flush=True)
    def tick(): T[0] += R.choice([5, 60, 3600, 7200]); return T[0] + R.choice([0, 0, 0.25, 0.123456789])
    def data(): return b'%d %d ' % (seed, R.getrandbits(60)) + R.randbytes(R.choice([0, 10, 200, 3000]))
    def away(p): unlock(p); nbin[0] += 1; os.rename(p, bin + '/%d' % nbin[0])
    def know(p): s = os.stat(p); known[sha(p)] = (s.st_birthtime, s.st_size, s.st_mtime)
    def new(rel, d=None, bt=None):
        p = src + '/' + rel; q = p
        while len(q) > len(src): q = os.path.dirname(q); os.path.isdir(q) and unlock(q)
        if os.path.lexists(p) or any(os.path.isfile(src + '/' + '/'.join(rel.split('/')[:i])) for i in range(1, rel.count('/') + 1)): return
        os.makedirs(os.path.dirname(p), exist_ok=True); d = data() if d is None else d
        with open(p, 'wb') as f: f.write(d)
        t = tick(); settimes(p, bt or t, t); know(p); return p
    NAMES = ['a.mov', 'b.mov', 'c.txt', 'D.wav', 'e', 'f.tar.gz', '.hid', 'g h.mov', 'ü.mov', 'A.mov']; DIRS = ['', 'R1', 'R2', 'R1/S', 'x', 'R2/T/U']
    def name(): return (R.choice(DIRS) + '/' + R.choice(NAMES)).lstrip('/')
    for _ in range(R.randint(3, 9)): new(name())
    def on_source():
        was = [os.path.join(r, d) for r, y, _ in os.walk(src) for d in y if os.lstat(os.path.join(r, d)).st_flags & stat.UF_IMMUTABLE]; [unlock(d) for d in was]
        try: on_source0(); beside()
        finally: [os.chflags(d, os.lstat(d).st_flags | stat.UF_IMMUTABLE) for d in was if os.path.isdir(d) and not os.path.islink(d)]
    def beside():
        for r, y, x in os.walk(src):
            for n in y + x:
                p = os.path.join(r, n)
                if n.startswith('._'):
                    if not os.path.lexists(r + '/' + n[2:]) or not xattrs(r + '/' + n[2:]): away(p)
                    continue
                if os.path.islink(p): continue
                a = xattrs(p)
                if not a: continue
                w = b'\0\5\x16\7' + repr(sorted(a.items())).encode(); q = r + '/._' + n
                if not os.path.exists(q) or get(q) != w:
                    with open(q, 'wb') as f: f.write(w)
                    t = tick(); os.utime(q, (t, t))
    def shiftzone():
        z = R.choice([-9, -8, -1, 1, 2, 5.5, 8]) * 3600
        for r, y, x in os.walk(src):
            for n in x + y:
                p = os.path.join(r, n)
                if os.path.islink(p): continue
                f = os.lstat(p); unlock(p); settimes(p, f.st_birthtime + z, f.st_mtime + z); os.chflags(p, f.st_flags)
        T[0] += z; zones.append(z); note('src: another time zone', z)
    def on_source0():
        fs = files(src); k = R.choice(['new', 'new', 'grow', 'shrink', 'same', 'del', 'ren', 'rendir', 'swap', 'empty', 'another', 'another', 'tag', 'lock', 'mode', 'link', 'f2d', 'd2f', 'old', 'touch', 'case', 'deldir', 'dirmark', 'dirmark', 'rsrc', 'ds', 'again', 'dup', 'renumber'])
        if k == 'new': n = name(); note('src new', n) if new(n) else None; return
        if k == 'link':
            n = name(); p = src + '/' + n
            if not os.path.lexists(p) and os.path.isdir(os.path.dirname(p)): os.symlink(R.choice(['a.mov', '../x', '/nowhere']), p); note('src link', n)
            return
        ds = sorted({os.path.dirname(f) for f in fs} - {''})
        if k == 'dirmark' and ds:
            d = src + '/' + R.choice(ds); z = R.choice(['lock', 'hide', 'tag', 'date', 'unlock']); unlock(d); s = os.lstat(d)
            if z in ('lock', 'hide'): os.chflags(d, s.st_flags | (stat.UF_IMMUTABLE if z == 'lock' else stat.UF_HIDDEN))
            elif z == 'tag': setx(d, TAG, plistlib.dumps(['D%d' % R.randrange(99)], fmt=plistlib.FMT_BINARY))
            elif z == 'date': settimes(d, s.st_birthtime, tick())
            note('src folder', z, d[len(src) + 1:]); return
        if k == 'ds' and ds: open(src + '/' + R.choice(ds) + '/.DS_Store', 'wb').write(data()); note('src .DS_Store'); return
        if k in ('rendir', 'deldir') and ds:
            d = R.choice(ds)
            for r, y, x in os.walk(src + '/' + d): [unlock(os.path.join(r, f)) for f in x + y]
            unlock(src + '/' + d)
            if k == 'deldir': away(src + '/' + d); note('src deldir', d); return
            n = R.choice(DIRS[1:])
            if not os.path.lexists(src + '/' + n) and not (n + '/').startswith(d + '/') and os.path.isdir(os.path.dirname(src + '/' + n)): os.rename(src + '/' + d, src + '/' + n); note('src rendir', d, '->', n)
            return
        fs = [f for f in fs if not os.path.islink(src + '/' + f)]
        if not fs: return
        [unlock(src + '/' + d) for d in ds]
        f = R.choice(fs); p = src + '/' + f; unlock(p); os.chmod(p, 0o644); s = os.stat(p); bt = s.st_birthtime
        if k in ('grow', 'shrink', 'same', 'empty'):
            d = get(p); d = d + data() if k == 'grow' else d[:len(d) // 2] if k == 'shrink' else b'' if k == 'empty' else (data() + bytes(len(d)))[:len(d)]
            with open(p, 'wb') as h: h.write(d)
            settimes(p, bt, tick()); know(p); note('src', k, f, len(d))
        elif k == 'del': away(p); note('src del', f)
        elif k == 'another':                     # another file takes the name; sometimes with the same size, sometimes even with the same date
            d = data(); z = R.random(); d = (d + bytes(s.st_size))[:s.st_size] if z < 0.5 and s.st_size else d; away(p); open(p, 'wb').write(d); t = tick(); settimes(p, t, s.st_mtime if z < 0.25 and t > 0 else t); know(p); note('src another', f, len(d), 'same size' if z < 0.5 else '', 'same date' if z < 0.25 else '')
        elif k == 'old': away(p); d = data(); open(p, 'wb').write(d); settimes(p, bt, s.st_mtime - 5000); know(p); note('src older version', f, len(d))
        elif k == 'touch': settimes(p, bt, tick()); note('src touch', f)
        elif k == 'tag': setx(p, TAG, plistlib.dumps(['T%d' % R.randrange(99)], fmt=plistlib.FMT_BINARY)); note('src tag', f)
        elif k == 'rsrc': setx(p, 'com.apple.ResourceFork', R.randbytes(R.choice([100, 3000]))); setx(p, 'com.apple.FinderInfo', R.randbytes(8) + bytes(24)); note('src resource fork', f)
        elif k == 'lock': os.chflags(p, s.st_flags | R.choice([stat.UF_IMMUTABLE, stat.UF_HIDDEN])); note('src flags', f)
        elif k == 'mode': os.chmod(p, R.choice([0o600, 0o755, 0o644, 0o640])); note('src mode', f)
        elif k in ('ren', 'case'):
            n = name() if k == 'ren' else os.path.join(os.path.dirname(f), os.path.basename(f).swapcase())
            q = src + '/' + n
            if os.path.isdir(os.path.dirname(q)) and (not os.path.lexists(q) or (k == 'case' and os.path.samefile(p, q))): os.rename(p, q); note('src', k, f, '->', n)
        elif k == 'swap' and len(fs) > 1:
            g = R.choice([x for x in fs if x != f]); q = src + '/' + g; unlock(q); os.rename(p, W + '/t'); os.rename(q, p); os.rename(W + '/t', q); note('src swap', f, g)
        elif k == 'again':                       # the same file, put back from a backup
            subprocess.run(['/bin/cp', '-p', p, W + '/t'], check=True); away(p); os.rename(W + '/t', p); note('src put back the same', f)
        elif k == 'dup':
            n = os.path.splitext(f); n = n[0] + ' copy' + n[1]
            if not os.path.lexists(src + '/' + n): subprocess.run(['/bin/cp', '-p', p, src + '/' + n], check=True); note('src duplicate', n)
        elif k == 'renumber':                    # a sequence: 1 is deleted, 2 becomes 1, 3 becomes 2
            q = [os.path.join(os.path.dirname(f), 'S_%d.dpx' % i) for i in range(4)]; have = [x for x in q if os.path.isfile(src + '/' + x)]
            if len(have) < 4:
                t = tick()
                for x in q:
                    if not os.path.lexists(src + '/' + x): open(src + '/' + x, 'wb').write(R.randbytes(300)); settimes(src + '/' + x, t, t); know(src + '/' + x)
                note('src sequence', q[0])
            else:
                for x in q: unlock(src + '/' + x)
                away(src + '/' + q[0]); [os.rename(src + '/' + q[i + 1], src + '/' + q[i]) for i in range(3)]; note('src renumbered', q[0])
        elif k == 'f2d': away(p); new(f + '/in.mov'); note('src file -> folder', f)
        elif k == 'd2f' and ds:
            d = R.choice(ds)
            for r, y, x in os.walk(src + '/' + d): [unlock(os.path.join(r, f)) for f in x + y]
            unlock(src + '/' + d)
            away(src + '/' + d); new(d); note('src folder -> file', d)
    def in_copy():
        for r, y, x in os.walk(dst): [unlock(os.path.join(r, d)) for d in y]
        fs = [f for f in files(dst) if not os.path.islink(dst + '/' + f)]; k = R.choice(['edit', 'edit', 'del', 'ren', 'own', 'own', 'tag', 'lock', 'cut', 'mvdir', 'filefordir', 'ds', 'lockdir'])
        dd = [d for d in sorted({os.path.dirname(f) for f in fs} - {''})]
        [unlock(dst + '/' + d) for d in dd]
        if k == 'own':
            n = name(); p = dst + '/' + n
            if os.path.isdir(dst) and not os.path.lexists(p) and not any(os.path.isfile(dst + '/' + '/'.join(n.split('/')[:i])) for i in range(1, n.count('/') + 1)):
                os.makedirs(os.path.dirname(p), exist_ok=True); d = b'mine ' + data(); open(p, 'wb').write(d); mine.add(sha(p)); touched.add(n); note('person: own file', n)
            return
        if k in ('mvdir', 'filefordir', 'lockdir') and dd:
            d = R.choice(dd); n = R.choice(['mine', d + ' old', 'R9'])
            if k == 'lockdir': os.chflags(dst + '/' + d, os.lstat(dst + '/' + d).st_flags | stat.UF_IMMUTABLE); note('person: locks folder', d); return
            if os.path.lexists(dst + '/' + n): return
            for r, _, x in os.walk(dst + '/' + d):
                for f in x:
                    q = os.path.join(r, f)
                    if not os.path.islink(q): mine.add(sha(q))
            os.rename(dst + '/' + d, dst + '/' + n); note('person: renames folder', d, '->', n)
            if k == 'filefordir': c = b'mine ' + data(); open(dst + '/' + d, 'wb').write(c); mine.add(sha(dst + '/' + d)); touched.add(d); note('person: puts a file in its place')
            return
        if k == 'ds' and dd:
            q = dst + '/' + R.choice(dd) + '/.DS_Store'
            if os.path.isfile(q): over.add(sha(q)); mine.discard(sha(q))                    # (Finder writes over it)
            open(q, 'wb').write(b'finder' + data()); note('person: .DS_Store'); return
        if not fs or k in ('mvdir', 'filefordir', 'lockdir', 'ds'): return
        f = R.choice(fs); p = dst + '/' + f
        if k in ('edit', 'cut'):
            unlock(p); os.chmod(p, 0o644); old = sha(p); d = get(p); d = b'edited ' + d + data() if k == 'edit' else b'cut ' + d[:len(d) // 2]; mine.discard(old); over.add(old); open(p, 'wb').write(d); mine.add(sha(p)); touched.add(f); note('person:', k, f, len(d)); time.sleep(0.01)
        elif k == 'del': mine.discard(sha(p)); unlock(p); nbin[0] += 1; os.rename(p, cbin + '/%d' % nbin[0]); touched.add(f); note('person: deletes', f)
        elif k == 'ren':
            n = name(); q = dst + '/' + n
            if os.path.isdir(os.path.dirname(q)) and not os.path.lexists(q): unlock(p); os.rename(p, q); touched.add(f); touched.add(n); mine.add(sha(q)); note('person: renames', f, '->', n)
        elif k == 'tag': unlock(p); setx(p, TAG, plistlib.dumps(['P%d' % R.randrange(99)], fmt=plistlib.FMT_BINARY)); note('person: tags', f)
        elif k == 'lock': os.chflags(p, os.lstat(p).st_flags | stat.UF_IMMUTABLE); note('person: locks', f)
    def go(fx=None, kill=False, why='', out=None, live=0, livecopy=0):
        before = {f: (sha(dst + '/' + f), os.lstat(dst + '/' + f)) for f in files(dst) if not os.path.islink(dst + '/' + f)}
        p = start(copy_args(src, dst, log), env_for(fx, out, roots, extra=EX)); t0 = time.time()
        for _ in range(live + livecopy):
            time.sleep(R.random() * 0.5)
            if p.poll() is None:
                try: in_copy() if livecopy and os.path.isdir(dst) and R.random() < 0.7 else on_source()
                except (FileNotFoundError, NotADirectoryError, FileExistsError, PermissionError, IsADirectoryError, AssertionError) as e: note('   (', repr(e)[:100], ')')
        r = finish(p, t0, 120); note('RUN', why, fx or out or '', '=>', brief(r), [x for x in problems(log) if x[0] != 'same_disk'])
        c = contents(dst) if os.path.isdir(dst) else {}; gone = contents(cbin)
        for h in mine:
            if h not in c: trouble.append('LOST what the person has made'); note('!! lost a content of the person')
        zs = {0} | {sum(zones[i:j]) for j in range(1, len(zones) + 1) for i in range(j)}          # (the dates of the disk may have moved in between)
        def newer(v, s): return v[1] >= s.st_size and any(abs(v[0] - s.st_birthtime - z) < 2.5 and v[2] - z >= s.st_mtime - 2.5 for z in zs)
        for f, (h, s) in before.items():
            if h in c or h not in known or h in mine or h in gone or h in over or any(k in c and newer(v, s) for k, v in known.items()): continue
            p = src + '/' + f; st = os.lstat(p) if os.path.isfile(p) and not os.path.islink(p) else None
            if st is None or not newer((st.st_birthtime, st.st_size, st.st_mtime), s): trouble.append('LOST a complete copy: ' + f); note('!! lost the copy', f, 'on the source now:', st and (st.st_size, st.st_birthtime, st.st_mtime), 'was', (s.st_size, s.st_birthtime, s.st_mtime))
        if r.hung: trouble.append('HUNG')
        if not fx and not out and r.rc not in (0, 1): trouble.append('code %s undisturbed' % r.rc); note(r.err[:300], r.out[-500:])
        if r.rc is not None and r.rc < 0 and not kill: trouble.append('CRASH %s' % r.rc); note(r.err[:500])
        return r
    go(why='first')
    for _ in range(R.randint(1, 4)):
        for _ in range(R.randint(0, 5)): on_source()
        if ZONE and R.random() < 0.5: shiftzone()
        for _ in range(R.choice([0, 0, 1, 2])): in_copy()
        z = R.random(); n = R.randint(1, 160)
        if z < 0.35: go(why='quiet')
        elif z < 0.55: go('op=*,root=%s,nth=%d,sig=9' % (R.choice(['dst', 'dst', 'log', 'src']), n), True, 'killed')
        elif z < 0.7: go('op=*,root=%s,nth=%d,sig=15' % (R.choice(['dst', 'src']), n), False, 'stopped')
        elif z < 0.78: go('op=*,root=dst,nth=%d,err=%d' % (n, R.choice([5, 28, 13, 1])), False, 'error in the copy')
        elif z < 0.83: go('op=*,root=log,nth=%d,err=%d' % (n, R.choice([5, 28])), False, 'error in the lists')
        elif z < 0.88: go('op=pwrite,root=dst,skip=%d,count=1,flip=1' % R.randint(0, 6), False, 'one bit wrong on the disk with the copy')
        elif z < 0.93: go(None, False, 'the source is pulled out for 3 s', 'root=src,nth=%d,stale=1,gone=2,cached=%d' % (n, R.choice([0, 1])))
        else: go('op=*,root=src,nth=%d,err=5' % n, False, 'one error on the source')
        if R.random() < 0.8: go('op=open,root=src,err=0,delay=%d;op=lstat,root=src,err=0,delay=%d' % (R.choice([20, 60]), R.choice([5, 20])), False, 'while things happen on the source', None, R.randint(1, 5))
        if MODE == 'copy' and R.random() < 0.8: go('op=open,root=src,err=0,delay=%d;op=lstat,root=src,err=0,delay=%d' % (R.choice([20, 60]), R.choice([5, 20])), False, 'while the person works in the copy', None, 0, R.randint(1, 4))
    r = go(why='last 1'); r = go(why='last 2')
    now = items(src); left = [x for x in problems(log) if x[0] != 'same_disk' and x[0][0].isupper() and (x[2] in now or x[2] == '.')]
    if not now: left = [x for x in left if x[0] != 'EMPTY_SOURCE']      # nothing is there any more: right
    if left: trouble.append('problems left on a healthy disk: %s' % left[:3])
    other = [x for x in problems(log) if x[0][0].isupper() and x not in left]; last = {v[3]: v[0] for v in (lambda V: V[max([i for i, v in enumerate(V) if v[0] == 'NEW_CHECK'], default=-1) + 1:])(verified(log))}
    wr = {k: w for k, w in last.items() if w not in ('OK', 'CHANGED', 'DAMAGED', 'GONE', 'REPLACED')}
    for k, w in wr.items():
        if os.path.isfile(src + '/' + k) and not os.path.islink(src + '/' + k) and os.path.getsize(src + '/' + k) > 0: trouble.append('the check finds %s %s, and it is on the source' % (w, k))
        else: other.append(['known: not on the source any more'])
    if r.rc != 0 and not left and not other and not shortened(log, dst): trouble.append('code %d without a reason' % r.rc)
    c = contents(dst); notes = {x[2] for x in problems(log)}
    for f, st in now.items():
        p, q = src + '/' + f, dst + '/' + f
        if os.path.basename(f).startswith('._'): continue
        if f.endswith('.DS_Store'): continue
        if stat.S_ISREG(st.st_mode):
            h = sha(p)
            if os.path.isfile(q) and sha(q) == h and not os.path.islink(q): continue
            if h in c: continue
            if f in touched or f in notes or any((f + '/').startswith(x + '/') for x in notes): continue          # the person's own version is there, and it is said
            trouble.append('NOT IN THE COPY: ' + f); note('!! not in the copy', f, st.st_size)
        elif stat.S_ISLNK(st.st_mode) and not (os.path.islink(q) and os.readlink(q) == os.readlink(p)) and f not in touched and f not in notes and not any((f + '/').startswith(x + '/') for x in notes): trouble.append('LINK ' + f)
        elif stat.S_ISDIR(st.st_mode) and not os.path.isdir(q) and not [x for x in problems(log) if x[0] in ('name_changed', 'name_collision') and (f + '/').startswith(x[2] + '/')]: trouble.append('FOLDER ' + f)
    for f in {x for x in touched if not x.endswith('.DS_Store')}:                                        # edited by the person, also on the source: is it said?
        if f in now and stat.S_ISREG(now[f].st_mode) and os.path.isfile(dst + '/' + f) and sha(dst + '/' + f) != sha(src + '/' + f) and f not in notes: trouble.append('OTHER CONTENT WITHOUT A WORD: ' + f)
    if [f for f in files(dst, True) if 'rescue_partial' in f and not [x for x in problems(log) if x[0] in ('half_left', 'HALF_COPIED') and os.path.basename(f) in x[1]]]: trouble.append('half-written file left')
    v = run(['verify', dst, '--log', log, '--fresh'], timeout=120)
    if r.rc == 0 and v.rc != 0: trouble.append('verify says %d: %s' % (v.rc, v.out.strip()[-300:]))
    if r.rc and not trouble: print('     ', seed, 'code 1 because of', [x[:2] for x in other][:3])
    if not VERB: print('seed %d: %s %s' % (seed, brief(r), ('  <<<<<< ' + ' | '.join(trouble)) if trouble else ''), flush=True)
    else: print('seed', seed, 'TROUBLE:' if trouble else 'fine', trouble)
    return trouble
bad = []
for s in range(A, B):
    try:
        if life(s): bad.append(s)
    except Exception as e: print('seed %d: script error %r line %s' % (s, e, sys.exc_info()[2].tb_next and sys.exc_info()[2].tb_next.tb_lineno)); bad.append(-s)
print('seeds with trouble:', bad, 'of', B - A); print(time.strftime('%H:%M:%S'))
