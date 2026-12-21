# helpers for the tests of exfat-doctor 1.2.2 (loaded with exec, python runs with -I).  Writes only below BASE and SCR.
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md"); _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import ctypes, hashlib, json, os, random, shutil, signal, stat, subprocess, sys, threading, time
BASE = os.environ.get('CASE_BASE', (_EXFAT_STRESS_HOME + '/rv2/proofs/reader/base'))
SCR = (_EXFAT_TEST_SCRATCH + '/me_rv2/reader')
EXE = os.environ.get('EXE_UNDER_TEST', (_EXFAT_STRESS_OLD + '/review2/exfat-doctor'))
LIB = (_EXFAT_STRESS_OLD + '/audit2/cases/fault/libfx.dylib')
MB = 1 << 20
EPERM, ENOENT, EINTR, EIO, ENXIO, EBADF, EACCES, EEXIST, ENODEV, ENOTDIR, EINVAL, EFBIG, ENOSPC, EROFS, EAGAIN, ETIMEDOUT, EDQUOT, ESTALE, ENOTCONN, ENOMEM = 1, 2, 4, 5, 6, 9, 13, 17, 19, 20, 22, 27, 28, 30, 35, 60, 69, 70, 57, 12


def newdir(name, base=None):
    n = 1
    while True:
        p = '%s/%s_%02d' % (base or BASE + '/new', name, n)
        if not os.path.lexists(p):
            try:
                os.makedirs(p)
                return p
            except FileExistsError:
                pass
        n += 1


def put(root, rel, data, mtime=1_700_000_000, btime=None):
    p = os.path.join(root, rel)
    assert p.startswith(BASE + '/') or p.startswith(SCR + '/'), p
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(data)
    if mtime is not None:
        os.utime(p, (mtime, mtime))
    return p


def get(p):
    with open(p, 'rb') as f:
        return f.read()


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


_libc = ctypes.CDLL(None, use_errno=True)
_libc.listxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_int]
_libc.listxattr.restype = ctypes.c_ssize_t
_libc.getxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
_libc.getxattr.restype = ctypes.c_ssize_t
_libc.setxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
_libc.setxattr.restype = ctypes.c_int


def xattrs(p):
    b = os.fsencode(p)
    n = _libc.listxattr(b, None, 0, 1)
    if n <= 0:
        return {}
    buf = ctypes.create_string_buffer(n)
    n = _libc.listxattr(b, buf, n, 1)
    out = {}
    for name in buf.raw[:n].split(b'\0'):
        if not name or name in (b'com.apple.provenance', b'com.apple.macl', b'com.apple.rootless'):
            continue
        m = _libc.getxattr(b, name, None, 0, 0, 1)
        v = ctypes.create_string_buffer(max(m, 1))
        m = _libc.getxattr(b, name, v, m, 0, 1)
        out[name.decode()] = v.raw[:m]
    return out


def setx(p, name, value):
    if _libc.setxattr(os.fsencode(p), name.encode(), value, len(value), 0, 1) != 0:
        raise OSError(ctypes.get_errno(), p)


class Result:
    def __init__(self, rc, out, err, secs, hung=False):
        self.rc, self.out, self.err, self.secs, self.hung = rc, out, err, secs, hung
        self.ev = []
        for l in out.splitlines():
            if l.startswith('{'):
                try:
                    self.ev.append(json.loads(l))
                except ValueError:
                    pass

    def last(self, name):
        x = [e for e in self.ev if e.get('event') == name]
        return x[-1] if x else {}

    def logs(self, all=False):
        return [e.get('message', '') for e in self.ev if e.get('event') == 'log' and (all or not e.get('message', '').startswith(('START', 'speed', 'FINISHED')))]


def env_for(fx=None, out=None, roots=None, log=None, trace=False, extra=None):
    e = dict(os.environ)
    for k in list(e):
        if k.startswith('FX'):
            del e[k]
    e['DYLD_INSERT_LIBRARIES'] = LIB
    if roots:
        e['FX_ROOTS'] = ';'.join('%s=%s' % kv for kv in roots.items())
    if fx:
        e['FX'] = fx
    if out:
        e['FX_OUT'] = out
    if log:
        e['FX_LOG'] = log
    if trace:
        e['FX_TRACE'] = '1'
    if extra:
        e.update(extra)
    return e


def start(args, env=None, exe=None, **kw):
    return subprocess.Popen([exe or EXE] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env or env_for(), cwd='/', **kw)


def finish(p, t0, timeout=300):
    hung = False
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        hung = True
        p.kill()
        out, err = p.communicate()
    return Result(p.returncode, out.decode('utf-8', 'replace'), err.decode('utf-8', 'replace'), time.time() - t0, hung)


def run(args, env=None, timeout=300, exe=None):
    t0 = time.time()
    return finish(start(args, env, exe), t0, timeout)


def copy_args(src, dst, log, verify=True, more=()):
    return ['copy', src, dst, '--log', log, '--speed', 'full', '--progress-json'] + (['--verify'] if verify else []) + list(more)


CK = ('filesCopied', 'filesSkipped', 'filesFailed', 'filesDamaged', 'dirsFailed', 'symlinks', 'bytesBad', 'xattrFailed', 'keptAside', 'changedInCopy', 'outages', 'pass', 'problems', 'notes')
VK = ('ok', 'damaged', 'mismatch', 'sizeDiff', 'missing', 'readError', 'notCopied', 'notChecked', 'alreadyVerified', 'filesTotal', 'problems')


def brief(r):
    c, v = r.last('copied'), r.last('verified')
    s = 'rc=%s%s' % (r.rc, ' HUNG' if r.hung else '')
    if c:
        s += '  copy[' + ', '.join('%s %s' % (k, c.get(k)) for k in CK if c.get(k)) + ']'
    if v:
        s += '  verify[' + ', '.join('%s %s' % (k, v.get(k)) for k in VK if v.get(k)) + ']'
    if r.err.strip():
        s += '  stderr=%r' % r.err.strip()[:300]
    return s


def lines(p):
    try:
        with open(p, encoding='utf-8', errors='replace') as f:
            return f.read().split('\n')
    except FileNotFoundError:
        return []


def manifest(log, tag='copy'):
    return [l.split('\t') for l in lines('%s/%s.manifest.tsv' % (log, tag))[1:] if l]


def problems(log, tag='copy'):
    return [l.split('\t') for l in lines('%s/%s.problems.tsv' % (log, tag))[1:] if l]


def errors(log, tag='copy'):
    return [l.split('\t') for l in lines('%s/%s.errors.tsv' % (log, tag))[1:] if l]


def verified(log, tag='copy_verify'):
    return [l.split('\t') for l in lines('%s/%s.verified.tsv' % (log, tag))[1:] if l.count('\t') > 2]      # (the Python tool has marker lines between)


def result(log, tag='copy'):
    try:
        return json.loads(get('%s/%s.result.json' % (log, tag)))
    except Exception as e:
        return repr(e)


def items(root):
    out = {}
    for r, ds, fs in os.walk(root):
        for n in ds + fs:
            p = os.path.join(r, n)
            out[os.path.relpath(p, root)] = os.lstat(p)
    return out


SYSTEM = {'.Spotlight-V100', '.fseventsd', '.TemporaryItems', 'System Volume Information', '.DocumentRevisions-V100', '.exfatdoctor'}


def compare(src, dst, trash=True, dates=True, attrs=True, skip=()):
    """Everything that is in src and is not the same in dst: a list of (what, path)."""
    bad = []
    for rel, st in sorted(items(src).items()):
        top = rel.split('/')[0]
        if top in SYSTEM or any(rel == s or rel.startswith(s + '/') for s in skip):
            continue
        drel = rel
        if top == '.Trashes':
            if not trash:
                continue
            drel = '原盘废纸篓里的文件' + rel[len('.Trashes'):]
        s, d = os.path.join(src, rel), os.path.join(dst, drel)
        try:
            dt = os.lstat(d)
        except OSError:
            bad.append(('MISSING', rel))
            continue
        if stat.S_IFMT(st.st_mode) != stat.S_IFMT(dt.st_mode):
            bad.append(('TYPE', rel))
            continue
        if stat.S_ISLNK(st.st_mode):
            if os.readlink(s) != os.readlink(d):
                bad.append(('LINK', rel))
            continue
        if stat.S_ISREG(st.st_mode):
            if st.st_size != dt.st_size:
                bad.append(('SIZE %d/%d' % (st.st_size, dt.st_size), rel))
            elif sha(s) != sha(d):
                bad.append(('CONTENT', rel))
        if dates and stat.S_ISREG(st.st_mode) and abs(st.st_mtime - dt.st_mtime) > 2.5:
            bad.append(('DATE', rel))
        if dates and stat.S_ISDIR(st.st_mode) and top != '.Trashes' and abs(st.st_mtime - dt.st_mtime) > 2.5:
            bad.append(('DIRDATE', rel))
        if attrs and top != '.Trashes' and xattrs(s) != xattrs(d):
            bad.append(('XATTR', rel))
        if attrs and (st.st_flags ^ dt.st_flags) & (stat.UF_HIDDEN | stat.UF_IMMUTABLE):
            bad.append(('FLAGS', rel))
    return bad


def contents(root):
    """hash -> list of files that have it"""
    out = {}
    for rel, st in items(root).items():
        if stat.S_ISREG(st.st_mode):
            out.setdefault(sha(os.path.join(root, rel)), []).append(rel)
    return out


def tree(root):
    return sorted(os.path.relpath(os.path.join(r, f), root) for r, _, fs in os.walk(root) for f in fs)


def flip(p, at):
    st = os.stat(p)
    with open(p, 'r+b') as f:
        f.seek(at); b = f.read(1); f.seek(at); f.write(bytes([b[0] ^ 255]))
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))


def shortened(log, dst):
    """Is the only thing that the check finds wrong that copies are smaller than they were made?  (Rule of 1.2.2: that is always said, also when the person did it.)"""
    last = {}
    try:
        for l in open(log + '/copy_verify.verified.tsv', encoding='utf-8', errors='surrogateescape').read().split('\n')[1:]:
            c = l.split('\t')
            if len(c) >= 4: last[c[3]] = c
    except OSError:
        return False
    bad = [c for c in last.values() if c[0] in ('MISMATCH', 'SIZE_DIFF', 'MISSING', 'READ_ERROR') and os.path.lexists(dst + '/' + c[3])]
    return bool(bad) and all(c[0] == 'SIZE_DIFF' and os.lstat(dst + '/' + c[3]).st_size < int(c[1]) for c in bad)
