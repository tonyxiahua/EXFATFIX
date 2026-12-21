# world.py - a small world (source, copy, lists) for exfat-doctor: what a person and a disk can do to it, and what must be true
# after every run.  Loaded with exec by machine.py and by the minimal scripts.  Writes only below the mount points of my
# own RAM volumes (S/mnt/..) or below BASES given by the caller.  Nothing is deleted: what goes is moved to "away".
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import ctypes, hashlib, json, os, random, re, signal, stat, subprocess, sys, time, unicodedata
M = (_EXFAT_STRESS_HOME + '/machine')
R2 = (_EXFAT_STRESS_HOME + '/machine')
S = (_EXFAT_TEST_SCRATCH + '/me_machine')
EXE = dict(real=R2 + '/exfat-doctor' + os.environ.get('XD_VERSION', ''), mini=M + '/exfat-doctor-mini' + os.environ.get('XD_VERSION', ''), old=R2 + '/exfat-doctor-121')      # XD_VERSION=_17d: those builds
LIB = M + '/libfy.dylib'
LOCKED, HIDDEN = stat.UF_IMMUTABLE, stat.UF_HIDDEN
PART = '.exfatdoctor_partial'
ASIDE = re.compile(r' \((原来就在这里的|旧的完整版本|旧的不完整版本|内容不一样的|以前没拷完的|读不出的|改过的不完整版本) \d+\)')

_libc = ctypes.CDLL(None, use_errno=True)
for n, a, r in (('listxattr', [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_int], ctypes.c_ssize_t),
                ('getxattr', [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int], ctypes.c_ssize_t),
                ('setxattr', [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int], ctypes.c_int),
                ('removexattr', [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int], ctypes.c_int),
                ('setattrlist', [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32], ctypes.c_int)):
    f = getattr(_libc, n); f.argtypes = a; f.restype = r
NOX = {b'com.apple.provenance', b'com.apple.macl', b'com.apple.rootless', b'com.apple.lastuseddate#PS'}


class AL(ctypes.Structure):
    _fields_ = [('n', ctypes.c_ushort), ('r', ctypes.c_uint16), ('c', ctypes.c_uint32), ('v', ctypes.c_uint32), ('d', ctypes.c_uint32), ('f', ctypes.c_uint32), ('k', ctypes.c_uint32)]


def settimes(p, b, m):
    """creation and modification date in nanoseconds, of a link itself"""
    al = AL(5, 0, 0x200 | 0x400, 0, 0, 0, 0)
    buf = (ctypes.c_long * 4)(b // 10**9, b % 10**9, m // 10**9, m % 10**9)
    if _libc.setattrlist(os.fsencode(p), ctypes.byref(al), buf, ctypes.sizeof(buf), 1) != 0:
        raise OSError(ctypes.get_errno(), 'setattrlist ' + p)


def getx(p):
    b = os.fsencode(p); n = _libc.listxattr(b, None, 0, 1)
    if n <= 0: return {}
    buf = ctypes.create_string_buffer(n); n = _libc.listxattr(b, buf, n, 1); out = {}
    for name in buf.raw[:n].split(b'\0'):
        if not name or name in NOX: continue
        m = _libc.getxattr(b, name, None, 0, 0, 1); v = ctypes.create_string_buffer(max(m, 1)); m = _libc.getxattr(b, name, v, m, 0, 1)
        out[name.decode()] = v.raw[:m]
    return out


def setx(p, n, v):
    if _libc.setxattr(os.fsencode(p), n.encode(), v, len(v), 0, 1) != 0: raise OSError(ctypes.get_errno(), 'setxattr ' + p)


def delx(p, n): _libc.removexattr(os.fsencode(p), n.encode(), 1)


_blobs = {}
def content(c):
    """the bytes for [seed, size, kind]: r random, z random with empty stretches, 0 only zeros"""
    k = tuple(c)
    if k not in _blobs:
        seed, size, kind = c
        d = random.Random(seed * 7919 + 13).randbytes(size) if kind != '0' else bytes(size)
        if kind == 'z' and size > 600:
            a = bytearray(d); n = size // 3 // 64 * 64; a[n:2 * n] = bytes(n); d = bytes(a)
        if len(_blobs) > 4000: _blobs.clear()
        _blobs[k] = d
    return _blobs[k]


def sha(b): return hashlib.sha256(b).hexdigest()


class It:
    __slots__ = ('k', 'sha', 'size', 'm', 'b', 'x', 'fl', 'to', 'ino', 'c', 'dev')
    def key(self): return (self.k, self.sha, self.size, self.m, self.b, self.fl, self.to, tuple(sorted(self.x.items())))


def norm(p): return unicodedata.normalize('NFC', p).lower()      # (not casefold: for a disk "ß" and "SS" are different names)


class Tree(dict):
    """a path is found whatever its letters are like: the disks of the copy do not tell capital letters, and HFS+ spells accents its own way"""
    def find(self, q):
        if q in self: return q
        if not hasattr(self, 'n'):
            self.n = [{f(k): k for k in self} for f in self.F]
        for f, m in zip(self.F, self.n):
            if f(q) in m: return m[f(q)]
        return None
    F = [lambda p: unicodedata.normalize('NFC', p), lambda p: unicodedata.normalize('NFC', p).lower(), norm]
    def at(self, q): q = self.find(q); return None if q is None else self[q]


def scan(root, blobs):
    """everything below root: path -> It"""
    out = Tree()
    def go(d, rel):
        for n in sorted(os.listdir(d)):
            p = d + '/' + n; r = rel + '/' + n if rel else n; st = os.lstat(p); i = It()
            i.size, i.m, i.b, i.fl, i.ino, i.c, i.dev = st.st_size, st.st_mtime_ns, int(st.st_birthtime * 1000) * 10**6, st.st_flags & (LOCKED | HIDDEN), st.st_ino, st.st_ctime_ns, st.st_dev
            i.sha = i.to = None; i.x = getx(p)
            if stat.S_ISREG(st.st_mode):
                i.k = 'file'
                with open(p, 'rb') as f: b = f.read()
                i.sha = sha(b)
                if i.sha not in blobs: blobs[i.sha] = b
            elif stat.S_ISLNK(st.st_mode): i.k = 'link'; i.to = os.readlink(p)
            elif stat.S_ISDIR(st.st_mode): i.k = 'dir'; i.size = 0; out[r] = i; go(p, r); continue
            else: i.k = 'other'
            out[r] = i
    if os.path.isdir(root): go(root, '')
    return out


def unesc(b):
    if b'\\' not in b: return os.fsdecode(b)
    out = bytearray(); i = 0
    while i < len(b):
        if b[i] == 0x5C and i + 1 < len(b):
            c = b[i + 1]
            if c == 0x78 and i + 3 < len(b): out.append(int(b[i + 2:i + 4], 16)); i += 4; continue
            out += {0x74: b'\t', 0x6E: b'\n', 0x72: b'\r', 0x5C: b'\\'}.get(c, b[i:i + 2]); i += 2
        else: out.append(b[i]); i += 1
    return os.fsdecode(bytes(out))


INCOPY = {'OK', 'DAMAGED', 'SHORT', 'SHRUNK', 'SYMLINK', 'DIR_EMPTY'}


class Lists:
    """the lists as they are now: last line of every path, and the line of its copy"""
    def __init__(self, log, tag='copy'):
        self.last, self.wrote, self.n = {}, {}, 0
        try: data = open('%s/%s.manifest.tsv' % (log, tag), 'rb').read()
        except FileNotFoundError: data = b''
        for n, l in enumerate(data.split(b'\n')[1:-1], 1):
            self.n = n; c = l.split(b'\t')
            if len(c) < 8: continue
            rel = unesc(c[6]); s = c[0].decode()
            if s == 'TAKEN': self.last.pop(rel, None); self.wrote.pop(rel, None); continue
            if s == 'GONE': self.last.pop(rel, None); self.wrote.pop(rel, None); continue          # settled: nothing is claimed about it any more
            row = dict(s=s, size=int(c[1]), m=int(c[2]), b=int(c[3]), ino=int(c[4]), sha=c[5].decode(), rel=rel, d=unesc(c[7]), n=n,
                       dm=float(c[8]) if len(c) > 8 and c[8] != b'-' else None, bad=int(c[9]) if len(c) > 9 else -1, lack=c[10].decode() if len(c) > 10 else '-', stamp=int(c[13]) if len(c) > 13 else -1, made=int(c[15]) if len(c) > 15 and c[15].isdigit() else n)
            old = self.last.get(rel)
            if s in INCOPY or s == 'YOURS': self.wrote.pop(rel, None)
            elif old and old['s'] in INCOPY: self.wrote[rel] = old
            self.last[rel] = row
        def rows(name):
            try: b = open('%s/%s' % (log, name), 'rb').read()
            except FileNotFoundError: return []
            return [l.split(b'\t') for l in b.split(b'\n')[1:-1]]
        self.problems = [(c[0].decode(), unesc(c[1]), unesc(c[2])) for c in rows(tag + '.problems.tsv') if len(c) >= 3]
        self.errors = [(c[1].decode(), unesc(c[3]), unesc(c[4])) for c in rows(tag + '.errors.tsv') if len(c) >= 5]
        self.verified = {}
        for c in rows(tag + '_verify.verified.tsv'):
            if len(c) >= 4: self.verified[unesc(c[3])] = c[0].decode()
        try: self.result = json.load(open('%s/%s.result.json' % (log, tag)))
        except Exception: self.result = None
        pd = '%s/%s.partial' % (log, tag)
        self.partial = sorted(os.listdir(pd)) if os.path.isdir(pd) else []

    def copy(self, rel):
        r = self.last.get(rel)
        return r if r and r['s'] in INCOPY else self.wrote.get(rel)


class Res:
    def __init__(self, rc, out, err, secs, hung):
        self.rc, self.out, self.err, self.secs, self.hung = rc, out, err, secs, hung; self.ev = []
        for l in out.splitlines():
            if l.startswith('{'):
                try: self.ev.append(json.loads(l))
                except ValueError: pass
    def last(self, n):
        x = [e for e in self.ev if e.get('event') == n]
        return x[-1] if x else {}
    def logs(self): return [e.get('message', '') for e in self.ev if e.get('event') in ('log', 'error')]


SYSTEM = {'.Spotlight-V100', '.fseventsd', '.TemporaryItems', 'System Volume Information', '.DocumentRevisions-V100', '.exfatdoctor'}


def up(p): return p.rsplit('/', 1)[0] if '/' in p else ''
def base(p): return p.rsplit('/', 1)[-1]


class World:
    """conf: sv, dv (folders on volumes), name, exe (mini/real), fake ('' or 'exfat'), T (factor for the waiting times)"""
    def __init__(self, conf):
        self.conf = conf; n = conf['name']
        self.bs, self.bd = '%s/%s' % (conf['sv'], n), '%s/%s' % (conf['dv'], n)
        self.src, self.sa, self.dst, self.da, self.log = self.bs + '/src', self.bs + '/away', self.bd + '/dst', self.bd + '/away', self.bd + '/log'
        for v in (conf['sv'], conf['dv']): assert os.path.ismount(v) or conf.get('anywhere'), 'no RAM volume at ' + v
        for p in (self.src, self.sa, self.da): os.makedirs(p)
        self.k = 0; self.blobs = {}
        self.mine = set()          # contents that the person made in the copy
        self.silent = {}           # path in the copy -> content that got there without a new date (damage, or moved there)
        self.silentsha = set()
        self.loose = set()         # paths in the copy whose attributes, marks or dates the person has changed
        self.moved = set()         # paths in the copy where the person has put something by renaming
        self.movedsha = set()      # and what it holds (the copier may give it another name later)
        self.good = False          # the last run was a good copy without faults, and nothing has happened since
        self.cut = False           # lines of the list were cut off since the last copy that went through
        self.killed = False        # a run was killed at some time: a note can be lost
        self.logfault = self.readfault = False; self.known = set(); self.evercut = False; self.sflags = set(); self.lastgood = None; self.bad = []; self.hist = []; self.ds = None; self.claimsbad = set(); self.oldver = False

    # --- what can be done to it

    def _p(self, side, rel):
        assert rel and not rel.startswith('/') and '..' not in rel.split('/'), rel
        return (self.src if side == 's' else self.dst) + '/' + rel

    def _free(self, *ps):
        """takes locks off (and off the folders), returns them"""
        was = []
        for p in ps:
            for q in (p, os.path.dirname(p)):
                try: st = os.lstat(q)
                except OSError: continue
                if st.st_flags & LOCKED: os.chflags(q, st.st_flags & ~LOCKED, follow_symlinks=False); was.append((q, st.st_flags))
        return was

    def _back(self, was, but=()):
        for q, f in was:
            if q in but or not os.path.lexists(q): continue
            os.chflags(q, f, follow_symlinks=False)

    def _away(self, side, p):
        self.k += 1; a = (self.sa if side == 's' else self.da) + '/%04d' % self.k
        os.rename(p, a); return a

    def do(self, o):
        """one change by the person (or the disk); False if it does not apply"""
        op = o['op']; side = op[0]; P = lambda r: self._p(side, r)
        self.good = False
        if op in ('s_put', 'd_put'):
            p = P(o['p'])
            if os.path.lexists(p) or not self._dirs(side, up(o['p'])): return False
            w = self._free(p)
            with open(p, 'wb') as f: f.write(content(o['c']))
            for n, v in (o.get('x') or {}).items(): setx(p, n, content(v))
            m = o.get('m'); settimes(p, o.get('b', m), m)
            if o.get('fl'): os.chflags(p, o['fl'])
            self._back(w)
            if side == 'd': self.mine.add(sha(content(o['c'])))
        elif op in ('s_dir', 'd_dir'):
            p = P(o['p'])
            if os.path.lexists(p) or not self._dirs(side, up(o['p'])): return False
            w = self._free(p); os.mkdir(p)
            for n, v in (o.get('x') or {}).items(): setx(p, n, content(v))
            self._back(w)
        elif op == 's_dress':               # dates and marks of a folder, when everything is in it
            p = P(o['p'])
            if not os.path.isdir(p) or os.path.islink(p): return False
            w = self._free(p)
            if 'm' in o: settimes(p, o['b'], o['m'])
            for n, v in (o.get('x') or {}).items(): setx(p, n, content(v))
            if o.get('fl'): os.chflags(p, o['fl'])
            self._back(w, but=(p,) if 'fl' in o else ())
        elif op in ('s_link', 'd_link'):
            p = P(o['p'])
            if os.path.lexists(p) or not self._dirs(side, up(o['p'])): return False
            w = self._free(p); os.symlink(o['to'], p); settimes(p, o['m'], o['m']); self._back(w)
        elif op in ('s_edit', 'd_edit'):    # in place: the same file, a new date
            p = P(o['p'])
            if not os.path.isfile(p) or os.path.islink(p): return False
            st = os.lstat(p); w = self._free(p)
            with open(p, 'r+b') as f: f.truncate(0); f.write(content(o['c']))
            settimes(p, int(st.st_birthtime * 1000) * 10**6 if side == 's' else st.st_mtime_ns - 10**9, o['m'])
            self._back(w)
            if side == 'd': self.mine.add(sha(content(o['c']))); self.silent.pop(norm(o['p']), None); self.loose.add(norm(o['p']))
        elif op in ('s_save', 'd_save'):    # a new file under the same name, as programs save
            p = P(o['p'])
            if not os.path.isfile(p) or os.path.islink(p): return False
            st = os.lstat(p); w = self._free(p); self._away(side, p)
            with open(p, 'wb') as f: f.write(content(o['c']))
            settimes(p, o['b'] if 'b' in o else int(st.st_birthtime * 1000) * 10**6, o['m']); self._back(w)
            if side == 'd': self.mine.add(sha(content(o['c']))); self.silent.pop(norm(o['p']), None); self.loose.add(norm(o['p']))
        elif op in ('s_mv', 'd_mv'):
            a, b = P(o['a']), P(o['b'])
            if not os.path.lexists(a) or (o['a'] + '/') == (o['b'] + '/')[:len(o['a']) + 1]: return False
            same = os.path.lexists(b) and os.path.samefile(a, b) if os.path.exists(a) and os.path.exists(b) else False
            if os.path.lexists(b) and not same or not self._dirs(side, up(o['b'])): return False
            st = os.lstat(a); w = self._free(a, b); os.rename(a, b)
            for q, f in w:
                q = b if q == a else q
                if os.path.lexists(q): os.chflags(q, f, follow_symlinks=False)
            if side == 'd': self._moved(o['a'], o['b'])
        elif op == 's_swap' or op == 'd_swap':
            a, b = P(o['a']), P(o['b'])
            if not os.path.lexists(a) or not os.path.lexists(b) or o['a'].startswith(o['b'] + '/') or o['b'].startswith(o['a'] + '/') or a == b: return False
            w = self._free(a, b); t = (self.sa if side == 's' else self.da) + '/swap'
            os.rename(a, t); os.rename(b, a); os.rename(t, b); self._back([x for x in w if x[0] not in (a, b)])
            if side == 'd': self._moved(o['a'], o['b']); self._moved(o['b'], o['a'])
        elif op == 's_shift':               # numbered anew: the first is gone, every other one moves up
            ps = [P(x) for x in o['ps']]
            if not all(os.path.isfile(p) for p in ps): return False
            w = self._free(*ps); ps = ps if o.get('up', 1) else ps[::-1]
            if o.get('rm', 1): self._away('s', ps[0])
            else: os.rename(ps[0], self.sa + '/shift')
            for a, b in zip(ps[1:], ps): os.rename(a, b)
            if not o.get('rm', 1): os.rename(self.sa + '/shift', ps[-1])
        elif op in ('s_rm', 'd_rm'):
            p = P(o['p'])
            if not os.path.lexists(p): return False
            w = self._free(p); self._away(side, p); self._back(w)
        elif op in ('s_cut', 's_hole', 's_flip', 'd_cut', 'd_hole', 'd_flip'):      # the date stays: a repair of the disk, or damage
            p = P(o['p'])
            if not os.path.isfile(p) or os.path.islink(p): return False
            st = os.lstat(p); w = self._free(p)
            with open(p, 'rb') as f: hb = sha(f.read())
            with open(p, 'r+b') as f:
                if op[2:] == 'cut':
                    if o['n'] >= st.st_size: self._back(w); return False
                    f.truncate(o['n'])
                elif op[2:] == 'hole': f.seek(o['at']); f.write(bytes(max(0, min(o['n'], st.st_size - o['at']))))
                else:
                    at = o['at'] % max(st.st_size, 1); f.seek(at); c = f.read(1) or b'\1'; f.seek(at); f.write(bytes([c[0] ^ 255]))
                    if side == 'd' and c == b'\0': self.holeflip = getattr(self, 'holeflip', set()) | {norm(o['p'])}      # (perhaps where zeros stand for what could not be read)
            settimes(p, int(st.st_birthtime * 1000) * 10**6, st.st_mtime_ns); self._back(w)
            if side == 'd':
                with open(p, 'rb') as f: h = sha(f.read())
                self.silent[norm(o['p'])] = h; self.silentsha.add(h)
                if hb in self.mine: self.mine.add(h)
        elif op in ('s_touch', 'd_touch'):
            p = P(o['p'])
            if not os.path.lexists(p): return False
            st = os.lstat(p); w = self._free(p); settimes(p, o.get('b', int(st.st_birthtime * 1000) * 10**6), o['m']); self._back(w)
            if side == 'd': self.loose.add(norm(o['p'])); self.mine.add(self.silent.get(norm(o['p']))); self.touched = getattr(self, 'touched', set()) | {norm(o['p'])}
        elif op in ('s_x', 'd_x'):
            p = P(o['p'])
            if not os.path.lexists(p): return False
            w = self._free(p)
            if o['v'] is None: delx(p, o['n'])
            else: setx(p, o['n'], content(o['v']))
            self._back(w)
            if side == 'd': self.loose.add(norm(o['p']))
        elif op in ('s_fl', 'd_fl'):
            p = P(o['p'])
            if not os.path.lexists(p): return False
            os.chflags(p, o['fl'], follow_symlinks=False)
            if side == 's' and self.conf.get('fake'): self.sflags.add(o['p'])      # (an exFAT disk does not tell that: nobody can know of it)
            if side == 'd': self.loose.add(norm(o['p']))
        elif op == 'copy_mv':               # the copy goes to another place, with its lists or without
            if not os.path.isdir(self.dst): return False
            n = self.bd + '/' + o['to']
            if os.path.lexists(n): return False
            w = self._free(self.dst); os.rename(self.dst, n); self.dst = n
            for q, f in w:
                if q != self.dst and os.path.lexists(q): os.chflags(q, f)
            if o.get('log') and os.path.isdir(self.log): os.rename(self.log, self.bd + '/' + o['log']); self.log = self.bd + '/' + o['log']
        elif op == 'copy_dup':              # Finder copies the copy to another place, and that one is used from now on
            if not os.path.isdir(self.dst): return False
            n = self.bd + '/' + o['to']
            if os.path.lexists(n): return False
            def dup(a, b):
                st = os.lstat(a)
                if stat.S_ISLNK(st.st_mode): os.symlink(os.readlink(a), b)
                elif stat.S_ISDIR(st.st_mode):
                    os.mkdir(b)
                    for x in sorted(os.listdir(a)): dup(a + '/' + x, b + '/' + x)
                else:
                    with open(a, 'rb') as f, open(b, 'wb') as g: g.write(f.read())
                    os.chmod(b, st.st_mode & 0o777)
                for x, v in getx(a).items(): setx(b, x, v)
                settimes(b, int(st.st_birthtime * 1000) * 10**6, st.st_mtime_ns)
                if st.st_flags & (LOCKED | HIDDEN): os.chflags(b, st.st_flags & (LOCKED | HIDDEN), follow_symlinks=False)
            dup(self.dst, n)
            self.dst = n
        elif op == 'cut_list':
            p = '%s/%s' % (self.log, o['f'])
            if not os.path.isfile(p): return False
            n = os.path.getsize(p); os.truncate(p, max(0, n - o['n']))
            if 'manifest' in o['f']: self.cut = self.evercut = True
        else: raise ValueError(op)
        return True

    def _dirs(self, side, rel):
        """the folder is there (and is one)"""
        p = self.src if side == 's' else self.dst
        if side == 'd' and not os.path.isdir(p): os.makedirs(p)
        for n in rel.split('/') if rel else []:
            p += '/' + n
            if not os.path.isdir(p) or os.path.islink(p):
                if os.path.lexists(p): return False
                w = self._free(p); os.mkdir(p); self._back(w)
        return True

    def _moved(self, a, b):
        """something in the copy was renamed: what is known about the path goes with it"""
        p = self.dst + '/' + b; a, b = norm(a), norm(b)
        self.moved.add(b)
        if os.path.isfile(p) and not os.path.islink(p):
            with open(p, 'rb') as f: h = sha(f.read())
            self.silent[b] = h; self.silentsha.add(h); self.movedsha.add(h)
        self.loose.add(b)
        for q in [x for x in self.loose if x.startswith(a + '/')]: self.loose.add(b + q[len(a):])
        for q in [x for x in self.moved if x.startswith(a + '/')]: self.moved.add(b + q[len(a):])
        for q, h in [x for x in self.silent.items() if x[0].startswith(a + '/')]: self.silent[b + q[len(a):]] = h

    # --- runs

    def run(self, o):
        """a run of copy or verify: {op: copy|verify, verify, fresh, fx, out, exe, more}; then everything is checked"""
        c = self.conf; e = {k: v for k, v in os.environ.items() if not k.startswith(('FX', 'XD', 'DYLD'))}
        e['DYLD_INSERT_LIBRARIES'] = c.get('lib', LIB); e['FX_ROOTS'] = 'src=%s;dst=%s;log=%s' % (self.src, self.dst, self.log)
        if o.get('fx'): e['FX'] = o['fx']
        if o.get('out'): e['FX_OUT'] = o['out']
        if c.get('fake'): e['FX_FAKE'] = 'root=src,fstype=%s,mount=1' % c['fake']
        self.k += 1; fxlog = '%s/fx%03d.log' % (self.bd, self.k); e['FX_LOG'] = fxlog
        exe = o.get('exe') or c['exe']
        if exe == 'mini': e.update(XD_CHUNK='8192', XD_SMALL='256', XD_TINY='64', XD_TIME=str(c.get('T', 0.1)))
        args = [EXE[exe]]
        if o['op'] == 'copy':
            args += ['copy', self.src, self.dst, '--log', self.log, '--speed', 'full', '--progress-json'] + (['--verify'] if o.get('verify') else [])
            if self.conf.get('report'): args += self._report(o)
        else: args += ['verify', self.dst, '--log', self.log, '--progress-json'] + (['--fresh'] if o.get('fresh') else [])
        args += o.get('more') or []
        before = scan(self.dst, self.blobs); s = scan(self.src, self.blobs); lb = Lists(self.log)
        t0 = time.time(); p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e, cwd='/'); hung = False
        try: out, err = p.communicate(timeout=o.get('timeout', 240))
        except subprocess.TimeoutExpired:
            hung = True; self._sample(p); p.kill(); out, err = p.communicate()
        r = Res(p.returncode, out.decode('utf-8', 'replace'), err.decode('utf-8', 'replace'), time.time() - t0, hung)
        after = scan(self.dst, self.blobs); s2 = scan(self.src, self.blobs); la = Lists(self.log)
        fired = [l[9:].strip() for l in open(fxlog, errors='replace') if 'FIRED' in l or 'PULLED' in l] if os.path.exists(fxlog) else []
        self.hist.append((o, r.rc, round(r.secs, 2), fired[:6]))
        self.r = r
        faulty = bool(o.get('fx') or o.get('out'))
        if r.rc == -9: self.killed = True
        if 'root=log' in (o.get('fx') or '') and fired: self.logfault = True
        if 'root=dst' in (o.get('fx') or '') + (o.get('out') or '') and fired: self.readfault = True
        if exe == 'old': self.good = False; self.old = True; return r
        (self.after_copy if o['op'] == 'copy' else self.after_verify)(o, r, before, after, s, s2, lb, la, faulty)
        return r

    def _sample(self, p):
        try: self.samp = subprocess.run(['/usr/bin/sample', str(p.pid), '1', '-file', '%s/sample_%s.txt' % (self.bd, p.pid)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20).stdout.decode('utf-8', 'replace')[:6000]
        except Exception as e: self.samp = repr(e)

    def say(self, kind, what): self.bad.append((kind, '%s' % (what,), len(self.hist) - 1))

    # --- what must be true

    def dirmap(self, l):
        m = {}
        for row in sorted([x for x in l.last.values() if x['s'] in INCOPY or x['s'] in ('YOURS', 'EMPTY_NOW')] + [x for x in l.wrote.values()], key=lambda x: x['n']):
            r, d = row['rel'], row['d']
            if row['s'] == 'DIR_EMPTY': m[r] = d
            while '/' in r and '/' in d: r, d = up(r), up(d); m[r] = d
        return m

    def diffs(self, s, d, l):
        """what of the source is not right in the copy: (what, path, path in the copy)"""
        out = []; dm = self.dirmap(l); fake = self.conf.get('fake')
        note = {}
        for k, why, rel in l.problems: note.setdefault(rel, set()).add(k)
        def place(rel):
            if rel in dm: return dm[rel]
            return (place(up(rel)) + '/' if '/' in rel else '') + base(rel)
        for rel, i in s.items():
            top = rel.split('/')[0]
            if top in SYSTEM or i.k == 'other': continue
            if top == '.Trashes' and i.k == 'dir': continue
            if any(rel == k or rel.startswith(k + '/') for k in self.conf.get('skip', ())): continue
            row = l.last.get(rel)
            if i.k == 'dir': q = place(rel)
            elif row and (row['s'] in INCOPY or row['s'] in ('YOURS', 'EMPTY_NOW')): q = row['d']
            else:
                row2 = l.copy(rel); q = row2['d'] if row2 else (place(up(rel)) + '/' if '/' in rel else '') + base(rel)
                if '.Trashes' == top and not row2: q = '原盘废纸篓里的文件' + rel[9:]
            j = d.at(q); n = note.get(rel, set())
            if j is None: out.append(('MISSING', rel, q)); continue
            if j.k != i.k: out.append(('TYPE', rel, q)); continue
            yours = False
            if base(rel) == '.DS_Store' and i.k == 'file': continue
            if i.k == 'link':
                if i.to != j.to:
                    if row and row['s'] == 'YOURS' and 'changed_in_copy' in n: yours = True
                    else: out.append(('LINK', rel, q))
            if i.k == 'file' and i.sha != j.sha:
                if row and row['s'] == 'YOURS' and 'changed_in_copy' in n:
                    yours = True
                    if j.sha not in self.mine and norm(q) not in self.moved:
                        if norm(q) in getattr(self, 'touched', ()): self.known.add('K9-touched-by-a-person-then-damaged')
                        elif norm(q) in getattr(self, 'holeflip', ()): self.known.add('K11-a-wrong-byte-in-a-hole')
                        else: out.append(('SAYS-YOURS', rel, q))
                elif i.size == 0 and 'empty_now' in n: yours = True
                elif row and row['s'] == 'OK' and row['size'] == i.size and row['m'] == i.m // 10**9 and row['ino'] != i.ino and row['sha'] == j.sha: out.append(('M2-TOOK-THE-NAME', rel, q))
                else: out.append(('CONTENT %d/%d' % (i.size, j.size), rel, q))
            if yours or norm(q) in self.loose or row and row['s'] == 'YOURS' and 'changed_in_copy' in n: continue
            if abs(i.m - j.m) > 2.5e9 and 'dates' not in n: out.append(('DATE' if i.k != 'dir' else 'DIRDATE', rel, q))
            elif abs(i.b - j.b) > 2.5e9 and 'dates' not in n: out.append(('BDATE' if i.k != 'dir' else 'DIRBDATE', rel, q))
            if (not fake or (up(rel) + '/' if '/' in rel else '') + '._' + base(rel) in s) and any(j.x.get(a) != v for a, v in i.x.items()) and 'xattr' not in n and 'FAILED_XATTR' not in n:
                if getattr(self, 'old', False) and row and row['stamp'] == -1: self.known.add('K7-attributes-after-an-old-list')
                elif fake and row and row['stamp'] == -1: self.known.add('M4-exfat-attributes-that-came-later')
                else: out.append(('XATTR', rel, q))
            if i.fl & ~j.fl and self.killed: self.known.add('K10-mark-lost-by-a-kill')
            elif i.fl & ~j.fl and 'flags' not in n and rel not in self.sflags and not (getattr(self, 'old', False) and (not row or row['stamp'] == -1)): out.append(('FLAGS', rel, q))
        e = {up(rel) for k, w, rel in l.problems if k == 'empty_now' or k[:1].isupper()}      # (a temporary file was made there, and nothing else)
        return [x for x in out if not (x[0] in ('DIRDATE', 'FLAGS', 'DIRBDATE') and x[1] in e)]

    def claims(self, l, d):
        """copies that are not what the list says: path in the copy -> why"""
        rows = {}; out = {}; self.who = {}; self.mk = {}
        for rel in set(l.last) | set(l.wrote):
            r = l.last.get(rel)
            if r and r['s'] in ('YOURS', 'EMPTY_NOW'): continue
            if r and r['s'] not in INCOPY: r = l.wrote.get(rel)
            if r and (norm(r['d']) not in rows or rows[norm(r['d'])]['n'] < r['n']): rows[norm(r['d'])] = r
        for q, r in rows.items():
            q = d.find(r['d']) or r['d']; j = d.get(q); self.who[q] = r['rel']; self.mk[q] = r['made']
            if base(q) == '.DS_Store' or base(q).startswith('.DS_Store ('): continue
            if j is None and (l.last.get(r['rel']) or {}).get('s', '').startswith('FAILED') and [1 for k, w, x in l.problems if k == 'kept_aside' and x == r['rel']]: continue      # put aside, said, and the new one could not be put there: FAILED, said
            if j is None: out[q] = 'missing'
            elif r['s'] == 'DIR_EMPTY': out.update({q: 'not a folder'} if j.k != 'dir' else {})
            elif r['s'] == 'SYMLINK': out.update({q: 'link'} if j.k != 'link' or r['sha'] != '-' and sha(os.fsencode(j.to)) != r['sha'] else {})
            elif j.k != 'file': out[q] = 'not a file'
            elif j.sha != r['sha']: out[q] = 'content'
        return out

    def poorer(self, a, b):
        """is there nothing in a that b has not?"""
        if len(a) > len(b): a = a.rstrip(b'\0') if len(a.rstrip(b'\0')) <= len(b) else None
        return a is not None and all(a[i:i + 64] == b[i:i + 64] or not any(a[i:i + 64]) for i in range(0, len(a), 64))

    def lost(self, before, after, lb, la, s):
        """contents that were in the copy and are nowhere any more"""
        have = {i.sha for i in after.values() if i.k == 'file'}; out = []
        own = {}
        for rel in set(lb.last) | set(lb.wrote):
            r = lb.copy(rel)
            if r: own.setdefault(before.find(r['d']) or r['d'], []).append(r)
        full = [self.blobs[h] for h in have]
        for q, i in before.items():
            if i.k != 'file' or i.size == 0 or i.sha in have or PART in q or base(q) == '.DS_Store' or re.match(r'\.[0-9a-f]{24}', base(q)): continue
            b = self.blobs[i.sha]; person = i.sha in self.mine
            if not any(b) and not person: continue
            rows = [r for r in own.get(q, []) if r['s'] in ('OK', 'DAMAGED', 'SHORT', 'SHRUNK')]
            ok = False
            for r in rows:
                k = s.get(r['rel'])
                if not k or k.k != 'file' or person and r['sha'] != i.sha: continue
                newer = abs(k.b // 10**9 - r['b']) <= 2 and k.m // 10**9 >= r['m'] and (k.size >= r['size'] or r['s'] != 'OK') and k.sha in have
                if newer and (r['sha'] == i.sha or i.sha in self.silentsha or r['s'] != 'OK'): ok = True
            if not ok and (not person or rows) and any(self.poorer(b, f) for f in full): ok = True
            if not ok: out.append((q, i.sha[:8], i.size, 'person' if person else 'silent' if i.sha in self.silentsha else 'copy', [(r['s'], r['rel'], r['sha'][:8]) for r in rows]))
        for q, i in before.items():      # links and folders of the person, empty files: at least as many as before
            if i.k == 'link' and not any(j.k == 'link' and j.to == i.to for j in after.values()):
                r = own.get(q, [])
                if not any(x['s'] == 'SYMLINK' and x['sha'] == sha(os.fsencode(i.to)) for x in r): out.append((q, 'link', i.to))
        return out

    def after_copy(self, o, r, before, after, s, s2, lb, la, faulty):
        f = not faulty; tag = 'free ' if f else ''
        if r.hung: self.say('hang', r.logs()[-3:]); return
        if r.rc not in (0, 1, 2, 3) and not (r.rc == -9 and 'sig=9' in (o.get('fx') or '') or r.rc == -9 and 'sigafter=9' in (o.get('fx') or '')): self.say('crash', (r.rc, r.err[-600:]))
        if {k: (i.ino, i.c, i.sha) for k, i in s.items()} != {k: (i.ino, i.c, i.sha) for k, i in s2.items()}: self.say('source-changed', [k for k in set(s) | set(s2) if k not in s or k not in s2 or (s[k].ino, s[k].c, s[k].sha) != (s2[k].ino, s2[k].c, s2[k].sha)][:4])
        x = self.lost(before, after, lb, la, s)
        ino = {r['ino'] for r in list(lb.last.values()) + list(lb.wrote.values()) if r['s'] in INCOPY}
        def taken(y): return len(y) > 5 - 1 and y[3] == 'copy' and all(q[1] in s and s[q[1]].ino not in ino and lb.copy(q[1]) and lb.copy(q[1])['ino'] != s[q[1]].ino for q in y[4]) and y[4]
        if [y for y in x if taken(y)]: self.known.add('M2b-overwritten-by-one-never-copied'); x = [y for y in x if not taken(y)]
        if x: self.say('lost', x[:3])
        # names that were given to something in the way are said
        if r.rc != -9:
            said = ' '.join(w for k, w, _ in la.errors if k == 'kept_aside') + ' ' + ' '.join(w for k, w, _ in la.problems if k == 'kept_aside')
            for q in after:
                if q not in before and PART not in q and ASIDE.search(base(q)) and unicodedata.normalize('NFC', base(q)) not in unicodedata.normalize('NFC', said) and q not in s and not any(norm(x['d']) == norm(q) for x in la.last.values()) and up(q) in before:
                    if r.rc == 2 and 'root=log' in (o.get('fx') or ''): self.known.add('K4-note-lost-with-the-log')
                    else: self.say('aside-unsaid', q)
        # the list: nothing that it calls copied may be wrong, unless it was wrong before (somebody has been there)
        cb = self.claims(lb, before); wb = {self.who[q] for q in cb}; mb = {self.mk[q] for q in cb}; ca = self.claims(la, after)      # (a copy whose name a folder has taken goes by another path from then on: p50)
        new = {q: w for q, w in ca.items() if q not in cb and self.who[q] not in wb and self.mk[q] not in mb and norm(q) not in self.silent}
        if r.rc not in (0, 1): new = {}; self.brokeoff = True       # (killed between the renaming and the line of the list: the next run has to mend that)
        if new and not (self.cut): self.say('list-wrong', [(q, w, q in before) for q, w in list(new.items())[:3]])
        if r.rc not in (0, 1):
            self.finished = False
            self.good = False
            if f and r.rc == 2: self.say('free-rc2', (r.err[-300:], [m for m in r.logs() if 'FATAL' in m][-2:]))
            if f and r.rc == 3: self.say('free-rc3', r.logs()[-3:])
            self.lastgood = None; return
        self.cut = False
        d = self.diffs(s, after, la); self.d = d
        caps = [p for p in la.problems if p[0][:1].isupper()]
        strict = bool(o.get('verify'))
        def excused(x):                      # without reading it back the copier goes by size and date: that is what it is meant to do
            return not strict and x[0].startswith('CONTENT') and after.at(x[2]) and self.silent.get(norm(x[2])) == after.at(x[2]).sha
        left = [x for x in d if not excused(x)]
        if r.rc == 0:
            if not f and any(x[0] == 'DIRDATE' for x in left): self.known.add('M3-folder-date'); left = [x for x in left if x[0] != 'DIRDATE']
            if left: self.say(tag + 'rc0-but ' + left[0][0].split()[0], left[:4])
            if caps: self.say('rc0-with-problems', caps[:3])
            parts = [q for q in after if PART in q and PART not in ''.join(k for k in s) ]
            if parts and 'op=unlink' not in (o.get('fx') or ''):                    # (a record in the folder of the lists alone goes at the next run)
                if self.killed or self.logfault: self.known.add('K3-litter-after-a-kill')
                else: self.say('rc0-left-partial', (parts[:3], la.partial[:3]))
        else:
            wrong = {norm(q) for q, st in la.verified.items() if st not in ('OK', 'DAMAGED', 'CHANGED', 'REPLACED', 'GONE')}
            for x in left:
                a = x[1]; names = {p[2] for p in caps}; named = a in names or '.' in names and len(a) == 0 or norm(x[2]) in wrong
                while not named and '/' in a: a = up(a); named = a in names
                if not named and '.' not in {p[2] for p in caps if p[0].startswith('DIR_')}: self.say(tag + 'rc1-unnamed ' + x[0].split()[0], (x, caps[:3])); break
            if f:
                for k, why, rel in caps:     # is it true?
                    if rel in s:
                        if k in ('DAMAGED', 'SHORT', 'SHRUNK') and s[rel].size == 0: continue       # empty now: the damaged copy is all that there is
                        if s[rel].k == 'dir' and not k.startswith('DIR_'): continue       # a folder has the name of the file that could not be copied
                        if k == 'GONE_BOTH' and '里面的' in why and not [1 for q in list(s) + list(after) if q.startswith(rel + '/')]: continue       # the folder that had this name before
                        if k == 'SHRUNK' and why.startswith('以前没能完整拷下来'): continue       # said once: what could not be read in time is not there any more
                        if not any(x[1] == rel or x[1].startswith(rel + '/') for x in d): self.say('false-alarm ' + k, (rel, why))
                    elif k in ('DAMAGED', 'SHORT', 'SHRUNK') and rel not in s and why.startswith('原盘上没有它了'): self.told = getattr(self, 'told', 0) + 1
                    elif k == 'GONE_BOTH' and rel not in s and rel not in after: self.told = 1
                    elif k == 'GONE_BOTH' and rel not in s and lb.copy(rel) and (after[rel].k != 'file' or after[rel].sha != lb.copy(rel)['sha']): self.told = 1      # something else that was kept aside has its name now
                    elif k == 'GONE_BOTH' and ('里面的' in why and not [1 for q in list(s) + list(after) if q.startswith(rel + '/')] or not after.find(rel) and rel not in s): self.told = getattr(self, 'told', 0) + 1       # true, and it is said once
                    elif '上次没拷成' not in why and '上一次' not in why and k not in ('HALF_COPIED',) and not (k == 'EMPTY_SOURCE' and not [1 for x, i in s.items() if i.k != 'dir' and x.split('/')[0] not in SYSTEM]): self.say('odd-problem ' + k, (rel, why))
        if f:
            c = r.last('copied')
            wrongnow = [q for q, st in la.verified.items() if st not in ('OK', 'DAMAGED', 'CHANGED', 'REPLACED', 'GONE')]
            if self.good is not False:       # the one before was good, too, and nothing has happened since
                g = self.good
                ch = [(q, 'new' if q not in before else 'gone' if q not in after else 'changed') for q in set(before) | set(after) if q not in before or q not in after or before[q].key() != after[q].key() and not any(k == 'empty_now' and norm(up(x)) == norm(q) for k, w, x in la.problems)]
                if r.rc != g and not ch and any(base(x['d']) == '.DS_Store' and x['s'] == 'DAMAGED' for x in la.last.values()): self.known.add('M5-damaged-DS_Store')
                elif r.rc != g and not (strict and not self.goodstrict) or ch or c.get('filesCopied') or c.get('keptAside') or la.n > lb.n + 1 or la.n < lb.n:
                    self.say('not-idempotent', (g, r.rc, ch[:4], 'copied %s aside %s lines %d->%d' % (c.get('filesCopied'), c.get('keptAside'), lb.n, la.n), [p for p in la.problems][:3]))
            self.good = r.rc if (strict or not self.silent) and not wrongnow else False; self.goodstrict = strict
            if self.good == 1 and caps and all(k == 'GONE_BOTH' for k, w, x in caps): self.good = 0         # (said once)
        else: self.good = False
        self.finished = True; self.rc = r.rc; self.lastgood = s if r.rc == 0 else None
        if r.rc == 0 and strict: self.silent = {q: h for q, h in self.silent.items() if after.at(q) and after.at(q).sha == h and q in {norm(x[2]) for x in d}}

    def after_verify(self, o, r, before, after, s, s2, lb, la, faulty):
        f = not faulty
        if r.hung: self.say('verify-hang', r.logs()[-3:]); return
        if r.rc not in (0, 1, 2, 3) and not (r.rc == -9 and ('sig=9' in (o.get('fx') or '') or 'sigafter=9' in (o.get('fx') or ''))): self.say('verify-crash', (r.rc, r.err[-600:]))
        if {k: (i.ino, i.c, i.sha) for k, i in before.items()} != {k: (i.ino, i.c, i.sha) for k, i in after.items()}: self.say('verify-changed-copy', '')
        if r.rc not in (0, 1):
            if f and lb.n and r.rc == 2 and any(x['s'] in INCOPY for x in lb.last.values()): self.say('verify-free-rc%d' % r.rc, r.err[-300:])
            return
        bad = self.claims(la, after); ver = {norm(q): x for q, x in la.verified.items()}; person = {q for q in bad if q in after and (after[q].sha in self.mine or norm(q) in self.moved or after[q].sha in self.movedsha) and ver.get(norm(q)) == 'CHANGED'}
        real = {q: w for q, w in bad.items() if q not in person}
        res = la.result or {}; whole = bool(res.get('finished')) and res.get('problems') == 0 and not self.cut
        if r.rc == 0:
            t = {q for q in real if norm(q) in getattr(self, 'touched', ()) and ver.get(norm(q)) == 'CHANGED'}
            if t: self.known.add('K9-touched-by-a-person-then-damaged'); real = {q: w for q, w in real.items() if q not in t}
            if real and self.evercut: self.known.add('K6-after-lines-of-the-list-were-lost')
            elif real: self.say('verify0-but-wrong', list(real.items())[:3])
            if not whole: self.say('verify0-but-copy-not-whole', (res, self.cut, getattr(self, 'finished', False)))
        elif f and not real and whole and not [1 for x in la.last.values() if x['s'] in ('DAMAGED', 'SHORT', 'SHRUNK')]:
            wr = [x for x, st in la.verified.items() if st in ('MISSING', 'SIZE_DIFF', 'MISMATCH')]
            if wr and not [x for x in la.last.values() if norm(x['d']) in {norm(q) for q in wr} and x['rel'] in s]: self.known.add('K1-variant')
            elif set(wr) == set() and [1 for x in la.last.values() if x['s'] == 'DAMAGED']: pass
            elif wr and all(la.verified[x] == 'MISSING' and not after.find(x) for x in wr): self.known.add('K12-moved-away-by-the-person')      # what the person had put there (YOURS) is gone again: true
            else: self.say('verify1-false-alarm', (r.last('verified'), [x for x in la.verified.items() if x[1] != 'OK'][:4]))
        for q in real:
            if ver.get(norm(q)) in ('OK', None, 'CHANGED') and r.rc == 1 and f and not self.evercut and not [1 for k, w, x in la.problems if k[:1].isupper() and (norm(x) == norm(self.who[q]))]: self.say('verify1-unnamed', (q, real[q], ver.get(norm(q)))); break
