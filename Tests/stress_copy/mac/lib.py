# helpers for my tests of 1.2.2 (macos part); writes only below HFS and APFS
import os as _os_env; _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md"); _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import os, sys, hashlib, subprocess, json, time, random, unicodedata, stat, errno, ctypes, shutil, signal, re, fcntl
R = (_EXFAT_STRESS_OLD)
HFS = R + "/fix2/mine/mac"                                        # HFS+
APFS = (_EXFAT_TEST_SCRATCH + "/me_mac")      # APFS
EXE = os.environ.get("EXE_UNDER_TEST", R + "/snap2/exfat-doctor")
OLD = R + "/audit/swift-core/build/.build/debug/exfat-doctor"
LIBF = HFS + "/fault/libfault2.dylib"
os.environ.setdefault("LC_ALL", "en_US.UTF-8")

def ok_place(p): assert os.fsdecode(p).startswith((HFS + "/", APFS + "/")), p

HT = os.environ.get("TBASE", APFS + "/mnt/hfs/t")              # HFS+ image on the SSD (the Rescue disk is kept busy by the other testers)
AT = APFS + "/mnt/apfs/t"
def newdir(name, base=None):
    base = base or HT; os.makedirs(base, exist_ok=True); p = base + "/" + name; k = 1
    while os.path.lexists(p): k += 1; p = f"{base}/{name}_{k}"
    os.makedirs(p); return p

def put(p, data=b"x", t=None, mode=None):
    ok_place(p); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f: f.write(data)
    if t is not None: os.utime(p, (t, t))
    if mode is not None: os.chmod(p, mode)
    return p

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

def files(root):
    out = {}
    for r, ds, fs in os.walk(root):
        for f in fs:
            p = os.path.join(r, f); out[os.path.relpath(p, root)] = p
    return dict(sorted(out.items()))

def events(txt):
    ev = []
    for l in txt.splitlines():
        if l.startswith("{"):
            try: ev.append(json.loads(l))
            except ValueError: pass
    return ev

def tool(args, env=None, exe=None, timeout=900, cwd="/"):
    e = dict(os.environ); e.update(env or {})
    t = time.time()
    try: p = subprocess.run([exe or EXE] + [os.fspath(a) for a in args], capture_output=True, env=e, timeout=timeout, cwd=cwd)
    except subprocess.TimeoutExpired as x: return dict(rc="TIMEOUT", out=(x.stdout or b"").decode("utf-8", "replace"), err=(x.stderr or b"").decode("utf-8", "replace"), ev=events((x.stdout or b"").decode("utf-8", "replace")), secs=timeout)
    out = p.stdout.decode("utf-8", "replace")
    return dict(rc=p.returncode, out=out, err=p.stderr.decode("utf-8", "replace"), ev=events(out), secs=time.time() - t)

def last(r, name):
    x = [e for e in r["ev"] if e.get("event") == name]; return x[-1] if x else {}

def copy(src, dst, log, *extra, env=None, exe=None, verify=True, timeout=900):
    a = ["copy", src, dst, "--log", log, "--speed", "full", "--progress-json"] + (["--verify"] if verify else []) + list(extra)
    return tool(a, env=env, exe=exe, timeout=timeout)

def verify(dst, log, *extra, env=None, exe=None, timeout=900):
    return tool(["verify", dst, "--log", log, "--progress-json", *extra], env=env, exe=exe, timeout=timeout)

def brief(r):
    c, v = last(r, "copied"), last(r, "verified"); s = f"exit {r['rc']}"
    if c: s += " | copied %s kept %s failed %s damaged %s links %s dirsFailed %s collisions %s aside %s changedInCopy %s xattrFailed %s problems %s notes %s" % tuple(c.get(k) for k in "filesCopied filesSkipped filesFailed filesDamaged symlinks dirsFailed collisions keptAside changedInCopy xattrFailed problems notes".split())
    if v: s += " || verify ok %s damaged %s mismatch %s size %s missing %s readErr %s notCopied %s notChecked %s already %s" % tuple(v.get(k) for k in "ok damaged mismatch sizeDiff missing readError notCopied notChecked alreadyVerified".split())
    f = [e["message"] for e in r["ev"] if e.get("event") == "error" or (e.get("event") == "log" and str(e.get("message", "")).startswith(("FATAL", "WARNING")))]
    f = [x for x in f if "same physical disk" not in x]
    if f: s += " || " + " / ".join(f)
    if r["err"].strip(): s += " || stderr: " + r["err"].strip()[:300]
    return s

def tsv(p):
    try:
        with open(p, "rb") as f: b = f.read()
    except OSError: return []
    return [[c.decode("utf-8", "surrogateescape") for c in l.split(b"\t")] for l in b.split(b"\n")[1:] if l]

def problems(log, tag="copy"): return [tuple(r) for r in tsv(f"{log}/{tag}.problems.tsv") if not (r[0] == "same_disk")]
def errs(log, tag="copy"): return [tuple(r[1:]) for r in tsv(f"{log}/{tag}.errors.tsv") if r[1] != "same_disk"]
def manifest(log, tag="copy"): return tsv(f"{log}/{tag}.manifest.tsv")
def vrows(log, tag="copy_verify"): return tsv(f"{log}/{tag}.verified.tsv")

L = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
L.setxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
L.getxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]; L.getxattr.restype = ctypes.c_ssize_t
L.listxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_int]; L.listxattr.restype = ctypes.c_ssize_t
L.mmap.restype = ctypes.c_void_p; L.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int64]
L.msync.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]; L.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]; L.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p]
L.mlock.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
L.setattrlist.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]

def xset(p, n, v):
    ok_place(p); n = n if isinstance(n, bytes) else n.encode()
    return "ok" if L.setxattr(os.fsencode(p), n, v, len(v), 0, 1) == 0 else errno.errorcode.get(ctypes.get_errno(), ctypes.get_errno())
def xget(p, n):
    n = n if isinstance(n, bytes) else n.encode(); k = L.getxattr(os.fsencode(p), n, None, 0, 0, 1)
    if k < 0: return None
    b = ctypes.create_string_buffer(max(k, 1)); k = L.getxattr(os.fsencode(p), n, b, k, 0, 1); return b.raw[:k] if k >= 0 else None
def xlist(p):
    n = L.listxattr(os.fsencode(p), None, 0, 1)
    if n <= 0: return []
    b = ctypes.create_string_buffer(n); n = L.listxattr(os.fsencode(p), b, n, 1); return [x.decode() for x in b.raw[:n].split(b"\0") if x and x != b"com.apple.provenance"]
def xall(p): return {n: hashlib.md5(xget(p, n) or b"").hexdigest()[:8] for n in xlist(p)}

class attrlist(ctypes.Structure): _fields_ = [("n", ctypes.c_ushort), ("r", ctypes.c_uint16), ("common", ctypes.c_uint32), ("vol", ctypes.c_uint32), ("dir", ctypes.c_uint32), ("file", ctypes.c_uint32), ("fork", ctypes.c_uint32)]
class timespec(ctypes.Structure): _fields_ = [("s", ctypes.c_long), ("ns", ctypes.c_long)]
def settimes(p, created, modified):
    ok_place(p); al = attrlist(5, 0, 0x200 | 0x400, 0, 0, 0, 0); b = (timespec * 2)(timespec(int(created), int((created % 1) * 1e9)), timespec(int(modified), int((modified % 1) * 1e9)))
    return "ok" if L.setattrlist(os.fsencode(p), ctypes.byref(al), ctypes.byref(b), ctypes.sizeof(b), 1) == 0 else errno.errorcode.get(ctypes.get_errno())

def drop(p):
    """throw a file's pages out of memory"""
    fd = os.open(p, os.O_RDONLY); n = os.fstat(fd).st_size
    if n:
        os.fsync(fd); m = L.mmap(None, n, 1, 1, fd, 0); L.msync(m, n, 0x12); L.munmap(m, n)
    os.close(fd)

def tree(root, content=True):
    """everything a person would care about, by path (bytes, NFD)"""
    out = {}
    for r, ds, fs in os.walk(os.fsencode(root)):
        for n in ds + fs:
            p = os.path.join(r, n); rel = os.path.relpath(p, os.fsencode(root)); s = os.lstat(p)
            if stat.S_ISLNK(s.st_mode): c = ("link", os.readlink(p))
            elif stat.S_ISDIR(s.st_mode): c = ("dir",)
            elif stat.S_ISREG(s.st_mode):
                try: c = ("file", s.st_size, sha(p)[:16] if content else "")
                except OSError as e: c = ("file", s.st_size, errno.errorcode[e.errno])
            else: c = ("special",)
            out[unicodedata.normalize("NFD", os.fsdecode(rel))] = dict(c=c, m=int(s.st_mtime), b=int(s.st_birthtime), fl=s.st_flags & 0x8002, x=xall(p), mode=s.st_mode & 0o777)
    return out

def lost(src, dst):
    """contents of the source that are nowhere in the copy"""
    have = set()
    for p in files(dst).values():
        try: have.add(sha(p))
        except OSError: pass
    return [k for k, p in files(src).items() if os.path.isfile(p) and not os.path.islink(p) and sha(p) not in have]
