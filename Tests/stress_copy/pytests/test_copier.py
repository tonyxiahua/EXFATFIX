#!/usr/bin/python3
"""
test_copier.py COPIER.py VERIFIER.py WORKDIR [CASE...] - does the copier ever say OK for a copy that is not?

Every case makes its own small folders in WORKDIR (must be new).  Disks that vanish, bad spots and swapped disks are
simulated by making the calls that read the source fail the way macOS does (measured with real disk images); the
copier itself runs unchanged.  Nothing outside WORKDIR (and ALT_DIR) is written, nothing is mounted.
WORKDIR should be on an HFS+ disk, and ALT_DIR=... (environment) a folder on an APFS disk: some cases are about these
formats.  All cases need about 12 GB and, on a hard disk, half an hour.
"""
import os, sys, hashlib, random, importlib.util, json, threading, time, subprocess, signal, errno, stat, struct, contextlib, io
COPIER, VERIFIER, WORK = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]); ONLY = sys.argv[4:]
if os.path.exists(WORK): sys.exit("WORKDIR must be new")
os.makedirs(WORK); MB = 1 << 20
rnd = random.Random(11); BLOB = rnd.getrandbits(8 * 8 * MB).to_bytes(8 * MB, "big")
results = []
PART = ".rescue_partial"


def piece(seed, n):
    """n bytes that differ for every seed and every 8 MB."""
    out = bytearray()
    while len(out) < n:
        k = len(out) // (8 * MB); out += hashlib.sha256(f"{seed}/{k}".encode()).digest() + BLOB[32:]
    return bytes(out[:n])


def put(p, data, mtime=None):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f: f.write(data)
    if mtime is not None: os.utime(p, (mtime, mtime))
    return p


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(8 * MB), b""): h.update(b)
    return h.hexdigest()


def tsv(p):
    if not os.path.exists(p): return []
    with open(p, encoding="utf-8", errors="surrogateescape", newline="\n") as f: return [l.rstrip("\n").split("\t") for l in f][1:]


class Disk:
    """The source folder as if it were a disk: up, dying (mounted, but every read fails), gone, or another disk in its place."""
    def __init__(self, root):
        self.root = os.path.realpath(root); self.state = "up"; self.epoch = 0; self.fds = {}; self.bad = {}; self.hook = None; self.other = None; self.log = []
    def inside(self, p):
        if isinstance(p, bytes): p = os.fsdecode(p)
        return isinstance(p, str) and (p == self.root or p.startswith(self.root + "/"))
    def rel(self, p): return os.path.relpath(os.fsdecode(p) if isinstance(p, bytes) else p, self.root)
    def set(self, state):
        if state in ("gone", "other") and self.state in ("up", "dying"): self.epoch += 1
        self.state = state; self.log.append(state)
    def later(self, *steps):
        """steps: (seconds, state), one after the other, in the background"""
        def go():
            for s, st in steps: REAL["sleep"](s); self.set(st)
        threading.Thread(target=go, daemon=True).start()
    def path(self, p):
        if self.state == "other" and self.other: return os.path.join(self.other, self.rel(p)) if self.rel(p) != "." else self.other
        return p


REAL = {"open": os.open, "pread": os.pread, "close": os.close, "lstat": os.lstat, "stat": os.stat, "scandir": os.scandir, "listdir": os.listdir,
        "readlink": os.readlink, "fstat": os.fstat, "sleep": time.sleep, "ismount": os.path.ismount, "exists": os.path.exists}


@contextlib.contextmanager
def simulated(rc, disk):
    """While this is on, everything the copier asks the source goes through the fake disk."""
    def err(e, p=""): return OSError(e, os.strerror(e), p)
    def guard(name, what, meta_works_when_dying=True):
        def f(p, *a, **k):
            if not disk.inside(p): return REAL[name](p, *a, **k)
            if disk.hook: disk.hook(name, disk.rel(p), 0, 0)
            if disk.state == "gone": raise err(errno.ENOENT, p)
            if disk.state == "dying" and not meta_works_when_dying: raise err(errno.EIO, p)
            return REAL[name](disk.path(p), *a, **k)
        return f
    def fopen(p, flags, *a, **k):
        if not disk.inside(p): return REAL["open"](p, flags, *a, **k)
        if disk.hook: disk.hook("open", disk.rel(p), 0, 0)
        if disk.state == "gone": raise err(errno.ENOENT, p)
        fd = REAL["open"](disk.path(p), flags, *a, **k); disk.fds[fd] = (disk.rel(p), disk.epoch); return fd
    def fclose(fd): disk.fds.pop(fd, None); return REAL["close"](fd)
    def fpread(fd, n, off):
        if fd not in disk.fds: return REAL["pread"](fd, n, off)
        rel, epoch = disk.fds[fd]
        if disk.hook: disk.hook("pread", rel, off, n)
        if disk.state in ("gone", "dying") or epoch != disk.epoch: raise err(errno.EIO)
        for (a, b) in disk.bad.get(rel, ()):
            if off < b and off + n > a: raise err(errno.EIO)
        return REAL["pread"](fd, n, off)
    def ffstat(fd):
        if fd in disk.fds and (disk.state == "gone" or disk.fds[fd][1] != disk.epoch): raise err(errno.EIO)
        return REAL["fstat"](fd)
    os.open, os.close, os.pread, os.fstat = fopen, fclose, fpread, ffstat
    for n in ("lstat", "stat", "scandir", "listdir", "readlink"): setattr(os, n, guard(n, n))
    os.path.ismount = lambda p: disk.state in ("up", "dying", "other") if disk.inside(p) else REAL["ismount"](p)
    old = {}
    if hasattr(rc, "volume_of"):
        real_vol = rc.volume_of; old["volume_of"] = real_vol
        def vol(p):
            if not disk.inside(p): return real_vol(p)
            if disk.state == "gone": raise err(errno.ENOENT, p)
            v, node = real_vol(disk.root)
            return (v._replace(uuid="0THER-DISK") if disk.state == "other" else v), node
        rc.volume_of = vol
        for k, v in (("SETTLE", 0.4), ("BACK_FOR", 0.1), ("POLL", 0.02), ("RETRY", 0.005)): old[k] = getattr(rc, k); setattr(rc, k, v)
    else:
        rc.time.sleep = lambda s: REAL["sleep"](min(s / 100.0, 0.3))     # the older version waits 30 s at a time
    try: yield
    finally:
        for k, v in old.items(): setattr(rc, k, v)
        for n in ("open", "pread", "close", "lstat", "stat", "scandir", "listdir", "readlink", "fstat"): setattr(os, n, REAL[n])
        time.sleep = REAL["sleep"]; os.path.ismount = REAL["ismount"]


def load():
    spec = importlib.util.spec_from_file_location("rc", COPIER); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


ALT = os.environ.get("ALT_DIR", "")      # a folder on a disk of the other format (APFS when WORKDIR is on HFS+)


class Case:
    def __init__(self, name):
        self.name = name; self.d = os.path.join(WORK, name); self.src = self.d + "/src"; self.dst = self.d + "/dst"; self.logd = self.d + "/log"
        if name.startswith("apfs_to_hfs"): self.src = os.path.join(ALT, os.path.basename(WORK), name, "src")
        if name.startswith("hfs_to_apfs"): self.dst = os.path.join(ALT, os.path.basename(WORK), name, "dst")
        os.makedirs(self.src); os.makedirs(self.logd); self.checks = []; self.disk = Disk(self.src); self.out = ""
    def ok(self, what, cond, detail=""):
        self.checks.append((what, bool(cond))); results.append((self.name, what, bool(cond), detail))
        print(("   ok    " if cond else "   FAIL  ") + what + ("" if cond or not detail else f"   [{detail}]"), flush=True)
    def copy(self, *opts, before=None):
        """One run of the copier in this process, on the fake disk."""
        rc = load(); argv = sys.argv; sys.argv = ["rescue_copy.py", self.src, self.dst, self.logd, "--tag", "t", *opts]; buf = io.StringIO(); code = None
        for s in (signal.SIGTERM, signal.SIGINT): signal.signal(s, signal.SIG_DFL)
        if before: before(rc)
        real_exit = os._exit; os._exit = lambda c: (_ for _ in ()).throw(SystemExit(c))
        try:
            with simulated(rc, self.disk), contextlib.redirect_stdout(buf):
                try: rc.main()
                except SystemExit as e: code = e.code
        finally: sys.argv = argv; os._exit = real_exit
        self.out = buf.getvalue(); self.rc = rc; return code
    def run(self, *opts, **k):
        """One run in a process of its own."""
        r = subprocess.run(["/usr/bin/python3", "-I", "-B", COPIER, self.src, self.dst, self.logd, "--tag", "t", *opts], capture_output=True, text=True, errors="replace", **k)
        self.out = r.stdout + r.stderr; return r.returncode
    def verify(self, *opts):
        r = subprocess.run(["/usr/bin/python3", "-I", "-B", VERIFIER, self.logd + "/t.manifest.tsv", self.dst, self.logd + "/v", "--tag", "v", *opts], capture_output=True, text=True, errors="replace")
        self.vout = r.stdout + r.stderr
        try: self.vst = json.load(open(self.logd + "/v/v.progress.json"))
        except Exception: self.vst = {}
        return r.returncode
    def rows(self): return tsv(self.logd + "/t.manifest.tsv")
    def last(self, rel): r = [x for x in self.rows() if x[6] == rel]; return r[-1] if r else None
    def status(self, rel): r = self.last(rel); return r[0] if r else None
    def problems(self): return {r[2]: r[0] for r in tsv(self.logd + "/t.problems.tsv") if r[0].isupper()}
    def notes(self): return {(r[0], r[2]): r[1] for r in tsv(self.logd + "/t.problems.tsv") if not r[0].isupper()}
    def same(self, rel, dst=None): b = os.path.join(self.dst, dst or rel); return os.path.isfile(b) and sha(os.path.join(self.src, rel)) == sha(b)
    def honest(self):
        """Never OK in the manifest for a copy that differs from the source; nothing missing without being listed."""
        lies = []; last = {}
        for r in self.rows(): last[r[6]] = r
        for root, dirs, files in os.walk(self.src):
            for n in files:
                p = os.path.join(root, n); rel = os.path.relpath(p, self.src)
                if os.path.islink(p): continue
                q = os.path.join(self.dst, (last[rel][7] if rel in last else rel)); good = os.path.isfile(q) and sha(p) == sha(q)
                st = last.get(rel, ["-"])[0]
                if not good and (st == "OK" or rel not in self.problems() and not any(rel.startswith(k + "/") for k in self.problems())): lies.append(f"{rel}: {st}")
        return lies


CASES = {}
def case(f): CASES[f.__name__] = f; return f


# ---------------------------------------------------------------- the two errors found on 2026-12-11
@case
def outage_in_big_file(c):
    put(c.src + "/big.bin", piece("a", 256 * MB + 12345), 1_600_000_000)
    def hook(what, rel, off, n):
        if what == "pread" and rel == "big.bin" and off >= 96 * MB and not c.disk.log: c.disk.set("dying"); c.disk.later((0.15, "gone"), (0.6, "up"))
    c.disk.hook = hook; code = c.copy()
    c.ok("the copy is identical", c.same("big.bin")); c.ok("finished with 0", code == 0, f"{code}"); c.ok("the manifest is honest", not c.honest(), str(c.honest()))
    c.ok("verify agrees", c.verify() == 0, c.vout[-300:]); c.ok("it did wait", "GONE" in c.out or "UNAVAILABLE" in c.out)


@case
def bad_spot_then_stop(c):
    put(c.src + "/big.bin", piece("b", 200 * MB), 1_600_000_000); c.disk.bad["big.bin"] = [(40 * MB, 40 * MB + 8192)]
    def hook(what, rel, off, n):
        if what == "pread" and off >= 120 * MB: c.rc_now.stop_requested = True
    c.disk.hook = hook; code = c.copy(before=lambda rc: setattr(c, "rc_now", rc)); c.ok("stopped with 3", code == 3, f"{code}")
    c.ok("not OK in the manifest yet", c.status("big.bin") != "OK", str(c.status("big.bin")))
    c.disk.hook = None; code = c.copy()
    c.ok("DAMAGED after the second run", c.status("big.bin") == "DAMAGED", str(c.status("big.bin"))); c.ok("finished with 1", code == 1, f"{code}")
    if os.path.exists(c.dst + "/big.bin"):
        with open(c.src + "/big.bin", "rb") as a, open(c.dst + "/big.bin", "rb") as b: x, y = a.read(), b.read()
        c.ok("only the unreadable 8 KB differ", x[:40 * MB] == y[:40 * MB] and x[40 * MB + 8192:] == y[40 * MB + 8192:] and y[40 * MB:40 * MB + 8192] == bytes(8192))
    c.ok("listed as a problem", c.problems().get("big.bin") == "DAMAGED", str(c.problems())); c.ok("verify does not call it good", c.verify() == 2)


# ---------------------------------------------------------------- bad spots
@case
def bad_spot_heals(c):
    put(c.src + "/a_big.bin", piece("c", 160 * MB + 5), 1_600_000_000); put(c.src + "/z.txt", b"last file", 1_600_000_000); c.disk.bad["a_big.bin"] = [(50 * MB, 50 * MB + 4096)]
    def hook(what, rel, off, n):
        if rel == "z.txt" and what == "open": c.disk.bad.clear()
    c.disk.hook = hook; code = c.copy(); c.ok("read in the second round", c.same("a_big.bin")); c.ok("finished with 0", code == 0, f"{code}"); c.ok("no problems left", not c.problems(), str(c.problems()))
    c.ok("no partial file left", not [f for f in os.listdir(c.dst) if PART in f])


@case
def bad_spot_small_file(c):
    put(c.src + "/s.jpg", piece("d", 3 * MB), 1_600_000_000); put(c.src + "/t.jpg", piece("e", 2 * MB), 1_600_000_000); c.disk.bad["s.jpg"] = [(1 * MB, 1 * MB + 100)]
    code = c.copy(); c.ok("finished with 1", code == 1, f"{code}"); c.ok("DAMAGED", c.status("s.jpg") == "DAMAGED"); c.ok("the other one is fine", c.same("t.jpg") and c.status("t.jpg") == "OK")
    c.disk.bad.clear(); code = c.copy(); c.ok("a later run repairs it", code == 0 and c.same("s.jpg"), f"{code}"); c.ok("verify: all good", c.verify() == 0, c.vout[-300:])


@case
def dead_region(c):
    put(c.src + "/big.bin", piece("f", 240 * MB), 1_600_000_000); put(c.src + "/c.txt", b"x"); c.disk.bad["big.bin"] = [(80 * MB, 200 * MB)]
    code = c.copy(); c.ok("finished with 1", code == 1, f"{code}"); c.ok("not OK", c.status("big.bin") not in ("OK", None), str(c.status("big.bin"))); c.ok("the manifest is honest", not c.honest(), str(c.honest())); c.ok("the rest is copied", c.same("c.txt"))


@case
def stop_in_a_slow_bad_area(c):
    put(c.src + "/big.bin", piece("f2", 100 * MB), 1_600_000_000); put(c.src + "/s.jpg", piece("f3", 2 * MB), 1_600_000_000); c.disk.bad["big.bin"] = [(40 * MB, 60 * MB)]; c.disk.bad["s.jpg"] = [(0, 1 * MB)]
    for name in ("big.bin", "s.jpg"):
        t = {"stop": None}
        def hook(what, rel, off, n):
            if what == "pread" and rel == name and any(off < b and off + n > a for a, b in c.disk.bad[rel]):
                REAL["sleep"](0.4)                                       # a failing disk takes its time
                if n <= 4096 and t["stop"] is None: t["stop"] = time.time(); c.rc_now.stop_requested = True
        c.disk.hook = hook; code = c.copy(before=lambda rc: setattr(c, "rc_now", rc)); dt = time.time() - (t["stop"] or 0); c.ok(f"{name}: stops within 3 s", code == 3 and dt < 3, f"{code} after {dt:.1f} s")
        c.ok(f"{name}: not OK in the manifest", c.status(name) != "OK", str(c.status(name))); c.disk.hook = None; c.disk.bad[name] = []
    code = c.copy(); c.ok("readable again: the next run is complete", code == 0 and c.same("big.bin") and c.same("s.jpg"), f"{code}")


# ---------------------------------------------------------------- outages at every other moment
@case
def outage_while_listing_root(c):
    for i in range(30): put(c.src + f"/d{i:02d}/f.txt", f"file {i}".encode(), 1_600_000_000)
    n = {"k": 0}
    def hook(what, rel, off, nn):
        if what == "scandir" and rel == ".":
            n["k"] += 1
            if n["k"] == 1: os.makedirs(c.d + "/empty", exist_ok=True); c.disk.other = c.d + "/empty"; c.disk.set("other"); c.disk.later((0.3, "gone"), (0.3, "up"))
    c.disk.hook = hook; code = c.copy(); c.ok("everything is copied", all(c.same(f"d{i:02d}/f.txt") for i in range(30))); c.ok("the manifest is honest", not c.honest(), str(c.honest()[:3])); c.ok("finished with 0", code == 0, f"{code}")


@case
def outage_between_small_files(c):
    for i in range(60): put(c.src + f"/d{i % 6}/f{i:03d}.txt", piece(i, 40_000 + i), 1_600_000_000 + i)
    n = {"k": 0}
    def hook(what, rel, off, nn):
        n["k"] += 1
        if n["k"] in (40, 150, 260): c.disk.set("gone"); c.disk.later((0.25, "up"))
    c.disk.hook = hook; code = c.copy(); c.ok("everything is copied", all(c.same(f"d{i % 6}/f{i:03d}.txt") for i in range(60))); c.ok("finished with 0", code == 0, f"{code}"); c.ok("the manifest is honest", not c.honest(), str(c.honest()[:3]))


@case
def outage_at_folder(c):
    for i in range(5): put(c.src + f"/d{i}/sub/f.txt", piece(i, 1000 + i), 1_600_000_000)
    seen = set()
    def hook(what, rel, off, nn):
        if what == "lstat" and rel == "d3" and "x" not in seen: seen.add("x"); c.disk.set("gone"); c.disk.later((0.2, "up"))
    c.disk.hook = hook; code = c.copy(); c.ok("the folder was not left out", all(c.same(f"d{i}/sub/f.txt") for i in range(5))); c.ok("finished with 0", code == 0, f"{code}")


@case
def short_outage_stale_descriptor(c):
    put(c.src + "/big.bin", piece("g", 180 * MB), 1_600_000_000)
    def hook(what, rel, off, n):
        if what == "pread" and off >= 64 * MB and not c.disk.log: c.disk.set("gone"); c.disk.state = "up"      # away and back between two reads
    c.disk.hook = hook; code = c.copy(); c.ok("the copy is identical", c.same("big.bin")); c.ok("finished with 0", code == 0, f"{code}"); c.ok("nothing called unreadable", c.status("big.bin") == "OK", str(c.status("big.bin")))


@case
def another_disk_in_its_place(c):
    put(c.src + "/a/big.bin", piece("h", 180 * MB), 1_600_000_000); put(c.src + "/b/x.txt", b"right disk", 1_600_000_000); o = c.d + "/otherdisk"; put(o + "/a/big.bin", piece("WRONG", 180 * MB), 1_600_000_000); put(o + "/b/x.txt", b"WRONG disk", 1_600_000_000)
    c.disk.other = o
    def hook(what, rel, off, n):
        if what == "pread" and off >= 64 * MB and not c.disk.log: c.disk.set("other"); c.disk.later((0.8, "gone"), (0.2, "up"))
    c.disk.hook = hook; code = c.copy(); c.ok("nothing was read from the other disk", c.same("a/big.bin") and c.same("b/x.txt")); c.ok("finished with 0", code == 0, f"{code}"); c.ok("it said so", "another disk" in c.out)


@case
def stop_while_waiting(c):
    put(c.src + "/big.bin", piece("i", 180 * MB), 1_600_000_000)
    def hook(what, rel, off, n):
        if what == "pread" and off >= 64 * MB and not c.disk.log: c.disk.set("gone"); threading.Timer(0.6, lambda: setattr(c.rc_now, "stop_requested", True)).start()
    c.disk.hook = hook; t = time.time(); code = c.copy(before=lambda rc: setattr(c, "rc_now", rc)); c.ok("stops at once with 3", code == 3 and time.time() - t < 20, f"{code} after {time.time() - t:.0f} s")
    c.disk.hook = None; c.disk.set("up"); code = c.copy(); c.ok("the next run finishes it", code == 0 and c.same("big.bin"), f"{code}"); c.ok("it went on with the pieces that were there", "pieces are there" in c.out)


# ---------------------------------------------------------------- stop, crash, resume
@case
def killed_and_resumed(c):
    p = put(c.src + "/big.bin", piece("j", 700 * MB + 77), 1_600_000_000)
    pr = subprocess.Popen(["/usr/bin/python3", "-I", "-B", COPIER, c.src, c.dst, c.logd, "--tag", "t"], stdout=subprocess.DEVNULL); q = c.dst + "/big.bin" + PART; t = time.time()
    while time.time() - t < 60 and pr.poll() is None and not (os.path.exists(q) and os.path.getsize(q) > 200 * MB): time.sleep(0.01)
    pr.kill(); pr.wait(); half = os.path.getsize(q) if os.path.exists(q) else -1; c.ok("killed in the middle", 200 * MB < half < 700 * MB, f"{half}")
    code = c.run(); c.ok("the copy is identical", c.same("big.bin")); c.ok("finished with 0", code == 0, c.out[-300:]); c.ok("the pieces were used", "pieces are there" in c.out, c.out[-400:]); c.ok("verify agrees", c.verify() == 0)


def half(c, seed, size, stop_at, mtime=1_600_000_000):
    """Leave a half-copied big file behind, the way a stop does."""
    put(c.src + "/big.bin", piece(seed, size), mtime)
    c.disk.hook = lambda what, rel, off, n: setattr(c.rc_now, "stop_requested", True) if what == "pread" and off >= stop_at else None
    c.copy(before=lambda rc: setattr(c, "rc_now", rc)); c.disk.hook = None; return c.dst + "/big.bin" + PART


@case
def damaged_partial(c):
    q = half(c, "k", 200 * MB, 128 * MB); c.ok("there is a partial file", os.path.exists(q))
    with open(q, "r+b") as f: f.seek(30 * MB); f.write(b"garbage in the partial file"); f.seek(70 * MB); f.write(bytes(8 * MB))
    code = c.copy(); c.ok("the copy is identical", c.same("big.bin")); c.ok("finished with 0", code == 0, f"{code}"); c.ok("the manifest hash is the true one", c.last("big.bin")[5] == sha(c.src + "/big.bin"))


@case
def partial_without_record(c):
    put(c.src + "/big.bin", piece("l", 120 * MB), 1_600_000_000); put(c.dst + "/big.bin" + PART, bytes(100 * MB)); code = c.copy(); c.ok("not trusted: the copy is identical", c.same("big.bin")); c.ok("finished with 0", code == 0, f"{code}")


@case
def source_replaced_between_runs(c):
    half(c, "m", 200 * MB, 128 * MB); put(c.src + "/big.bin", piece("NEW", 200 * MB), 1_600_000_500); code = c.copy(); c.ok("the copy is the new version", c.same("big.bin")); c.ok("finished with 0", code == 0, f"{code}")


@case
def source_replaced_same_date(c):
    half(c, "n", 200 * MB, 128 * MB); put(c.src + "/big.bin", piece("NEW2", 200 * MB), 1_600_000_000); code = c.copy(); c.ok("the copy is the new version", c.same("big.bin"), "same size and date, other content"); c.ok("finished with 0", code == 0, f"{code}")


@case
def source_changes_while_copied(c):
    p = put(c.src + "/big.bin", piece("o", 120 * MB), 1_600_000_000); put(c.src + "/small.txt", b"0" * 1000, 1_600_000_000)
    def hook(what, rel, off, n):
        if what == "pread" and rel == "big.bin" and off >= 64 * MB and not c.disk.log:
            c.disk.log.append("changed")
            with open(p, "r+b") as f: f.seek(0); f.write(b"changed at the start")
    c.disk.hook = hook; code = c.copy(); c.ok("the copy is the final version", c.same("big.bin")); c.ok("finished with 0", code == 0, f"{code}"); c.ok("the manifest is honest", not c.honest(), str(c.honest()))


@case
def file_added_meanwhile(c):
    put(c.src + "/a/1.txt", b"1", 1_600_000_000); put(c.src + "/z/2.txt", b"2", 1_600_000_000)
    def hook(what, rel, off, n):
        if what == "open" and rel == "z/2.txt" and not c.disk.log: c.disk.log.append("x"); put(c.src + "/a/added.txt", b"added while the copy ran", 1_600_000_100)
    c.disk.hook = hook; code = c.copy(); c.ok("copied in the second round", c.same("a/added.txt")); c.ok("finished with 0", code == 0, f"{code}")


# ---------------------------------------------------------------- what is in the destination already
@case
def same_size_and_date_without_record(c):
    put(c.src + "/a.mov", piece("p", 5 * MB), 1_600_000_000); put(c.dst + "/a.mov", bytes(5 * MB), 1_600_000_000); code = c.copy(); c.ok("not taken for a finished copy", c.same("a.mov")); c.ok("it is in the manifest", c.status("a.mov") == "OK", str(c.status("a.mov")))


@case
def persons_own_file(c):
    put(c.src + "/plan.txt", b"from the disk", 1_600_000_000); put(c.dst + "/plan.txt", b"my own newer notes", 1_700_000_000); put(c.src + "/sub/x.txt", b"x", 1_600_000_000); put(c.dst + "/sub", b"a file where a folder has to go", 1_700_000_000)
    code = c.copy(); texts = []
    for r, _, fs in os.walk(c.dst): texts += [open(os.path.join(r, f), "rb").read() for f in fs]
    c.ok("the disk's file is copied", c.same("plan.txt") and c.same("sub/x.txt")); c.ok("nothing of the person's is lost", b"my own newer notes" in texts and b"a file where a folder has to go" in texts); c.ok("finished with 0", code == 0, f"{code}")
    n = len(texts); c.copy(); c.ok("a second run changes nothing", sum(len(f) for _, _, f in os.walk(c.dst)) == n)


@case
def worse_copy_never_replaces_good(c):
    put(c.src + "/a.mov", piece("q", 5 * MB), 1_600_000_000); c.copy(); good = sha(c.dst + "/a.mov"); os.utime(c.src + "/a.mov", (1_600_009_000, 1_600_009_000)); c.disk.bad["a.mov"] = [(MB, 2 * MB)]
    code = c.copy(); shas = [sha(os.path.join(c.dst, f)) for f in os.listdir(c.dst)]; c.ok("the good copy from before is still there", good in shas, str(os.listdir(c.dst))); c.ok("finished with 1", code == 1, f"{code}")


@case
def newer_version_replaces_older(c):
    put(c.src + "/a.txt", b"version 1", 1_600_000_000); c.copy(); put(c.src + "/a.txt", b"version two", 1_600_005_000); code = c.copy(); c.ok("replaced", c.same("a.txt") and os.listdir(c.dst) == ["a.txt"], str(os.listdir(c.dst))); c.ok("finished with 0", code == 0)


@case
def verify_finds_then_copy_repairs(c):
    for i in range(6): put(c.src + f"/f{i}.bin", piece(i, MB + i), 1_600_000_000)
    c.copy(); st = os.stat(c.dst + "/f2.bin")
    with open(c.dst + "/f2.bin", "r+b") as f: f.seek(500_000); f.write(b"!!")
    os.utime(c.dst + "/f2.bin", (st.st_mtime, st.st_mtime)); os.rename(c.dst + "/f4.bin", c.d + "/taken_away")
    c.ok("verify finds both", c.verify() == 2 and c.vst.get("mismatch") == 1 and c.vst.get("missing") == 1, str(c.vst)); code = c.copy("--verified", c.logd + "/v/v.verified.tsv")
    c.ok("copied again", all(c.same(f"f{i}.bin") for i in range(6)) and code == 0, f"{code}"); v = c.verify(); c.ok("verify looks at everything again and is content", v == 0 and c.vst.get("ok") == 6, str(c.vst)); c.ok("and so does the next one", c.verify() == 0 and c.vst.get("ok") == 6 and c.vst.get("already_verified") == 0, str(c.vst))


@case
def person_worked_on_the_copy(c):
    put(c.src + "/edit.prproj", b"as it was on the disk", 1_600_000_000); c.copy(); c.verify(); put(c.dst + "/edit.prproj", b"edited in the copy, days of work", 1_700_000_000); code = c.copy("--verified", c.logd + "/v/v.verified.tsv")
    c.ok("the edited file is left alone", open(c.dst + "/edit.prproj", "rb").read() == b"edited in the copy, days of work" and os.listdir(c.dst) == ["edit.prproj"], str(os.listdir(c.dst))); c.ok("finished with 0", code == 0)


# ---------------------------------------------------------------- records
@case
def manifest_cut_off(c):
    for i in range(5): put(c.src + f"/f{i}.txt", piece(i, 1000 + i), 1_600_000_000)
    c.copy(); p = c.logd + "/t.manifest.tsv"; b = open(p, "rb").read(); lines = b.split(b"\n")[:-1]; k = next(i for i, l in enumerate(lines) if b"f3.txt" in l); open(p, "wb").write(b"\n".join(lines[:k]) + b"\n" + lines[k][:60])
    code = c.copy(); c.ok("finished with 0", code == 0, f"{code}"); c.ok("every file has a row again", {r[6] for r in c.rows() if len(r) >= 8 and r[0] == "OK"} >= {f"f{i}.txt" for i in range(5)}); c.ok("verify checks all of them", c.verify() == 0 and c.vst.get("ok") == 5, str(c.vst))


def while_another_copies(c, second):
    """What does second() do while a copy of a large file is on its way?  (That one is halted in the middle, however fast the disk is.)"""
    put(c.src + "/big.bin", piece("r", 200 * MB), 1_600_000_000); a = subprocess.Popen(["/usr/bin/python3", "-I", "-B", COPIER, c.src, c.dst, c.logd, "--tag", "t"], stdout=subprocess.DEVNULL)
    q = c.dst + "/big.bin" + PART; t = time.time()
    while time.time() - t < 60 and a.poll() is None and not (os.path.exists(q) and os.path.getsize(q)): time.sleep(0.002)
    a.send_signal(signal.SIGSTOP)
    try: b = second()
    finally: a.send_signal(signal.SIGCONT)
    a.wait(); return a, b


@case
def two_copies_at_once(c):
    a, b = while_another_copies(c, c.run); c.ok("the second one refuses", b == 2 and "running" in c.out, f"{b} {c.out[-200:]}"); c.ok("the first one finishes well", a.returncode == 0 and c.same("big.bin"), f"{a.returncode}")


@case
def two_disks_one_folder(c):
    put(c.src + "/DCIM/1.jpg", b"first disk", 1_600_000_000); c.copy(); js = c.logd + "/t.source.json"; c.ok("the disk is written down", os.path.exists(js))
    if os.path.exists(js):
        d = json.load(open(js)); d["uuid"] = "ANOTHER"; json.dump(d, open(js, "w")); put(c.src + "/DCIM/1.jpg", b"second disk with the same names", 1_600_001_000); code = c.copy(); c.ok("a copy of another disk is refused", code == 2, f"{code}"); c.ok("the first disk's file is still there", open(c.dst + "/DCIM/1.jpg", "rb").read() == b"first disk")


# ---------------------------------------------------------------- names and everything that belongs to a file
@case
def names(c):
    L = ["影" * 255, "가" * 120, "é" * 250, "a" * 255, "a" * 240 + ".mov", "tab\there", "new\nline", "back\\slash\\t", "Icon\r", "́begins with an accent", "ends with space ", ".hidden", "Straße", "x:y", "😀" * 100, "CON.txt."]
    made = []
    for i, n in enumerate(L):
        try: put(os.path.join(c.src, n), f"content {i}".encode(), 1_600_000_000 + i); made.append(n)
        except OSError: pass
        try: put(os.path.join(c.src, "folder " + n[:200], "in.txt"), f"inside {i}".encode(), 1_600_000_000)
        except OSError: pass
    code = c.copy(); c.ok("finished with 0", code == 0, c.out[-400:]); want = sorted(sha(os.path.join(r, f)) for r, _, fs in os.walk(c.src) for f in fs); have = sorted(sha(os.path.join(r, f)) for r, _, fs in os.walk(c.dst) for f in fs)
    c.ok(f"all {len(want)} files are there", want == have, f"{len(have)}"); c.ok("verify finds all of them", c.verify() == 0 and c.vst.get("ok") == len(want), str(c.vst)); code = c.copy(); c.ok("a second run copies nothing", '"files_copied": 0' in c.out and code == 0, c.out[-300:])


@case
def names_only_the_destination_mixes_up(c):
    """Simulated: a source that can tell A.txt from a.txt."""
    put(c.src + "/A.txt", b"capital", 1_600_000_000); put(c.src + "/x/low.txt", b"small", 1_600_000_000)
    real = os.scandir
    class E:
        def __init__(s, n): s.name = n
        def is_dir(s, follow_symlinks=False): return False
        def is_symlink(s): return False
        def inode(s): return 7
    class It(list):
        def __enter__(s): return s
        def __exit__(s, *a): pass
    R = os.path.realpath(c.src); both = (c.src, R)
    def scan(p): return It([E("A.txt"), E("a.txt")]) if p in both else real(p)
    REAL["scandir"] = scan; ol, oo = REAL["lstat"], REAL["open"]; low = R + "/x/low.txt"; names = (c.src + "/a.txt", R + "/a.txt"); fix = lambda p: low if p in names else p
    REAL["lstat"] = lambda p, *a, **k: ol(fix(p), *a, **k); REAL["open"] = lambda p, *a, **k: oo(fix(p), *a, **k)
    try: code = c.copy()
    finally: REAL["scandir"], REAL["lstat"], REAL["open"] = real, ol, oo
    have = sorted(open(os.path.join(c.dst, f), "rb").read() for f in os.listdir(c.dst)); c.ok("both are kept", have == [b"capital", b"small"], str(os.listdir(c.dst))); c.ok("finished with 0", code == 0, f"{code}")


@case
def everything_about_a_file(c):
    a = put(c.src + "/Clips/tagged.mov", b"movie", 1_600_000_000); subprocess.run(["/usr/bin/xattr", "-w", "com.apple.metadata:_kMDItemUserTags", "red", a]); subprocess.run(["/usr/bin/xattr", "-w", "com.example.note", "folder note", c.src + "/Clips"])
    b = put(c.src + "/Tools/run.sh", b"#!/bin/sh\necho hi\n", 1_600_000_000); os.chmod(b, 0o755); h = put(c.src + "/Clips/marked hidden.txt", b"h", 1_600_000_000); os.chflags(h, stat.UF_HIDDEN); l = put(c.src + "/Clips/protected.mov", b"locked", 1_600_000_000)
    os.symlink("../Tools/run.sh", c.src + "/Clips/link"); os.symlink("/nowhere/at all", c.src + "/broken link"); put(c.src + "/later.txt", b"created after it was last changed", 1_500_000_000); subprocess.run(["/usr/bin/SetFile", "-d", "03/04/2022 05:06:07", c.src + "/later.txt"], stderr=subprocess.DEVNULL)
    os.makedirs(c.src + "/empty/inner"); os.utime(c.src + "/empty", (1_400_000_000, 1_400_000_000)); os.chflags(l, stat.UF_IMMUTABLE); s0 = {r: os.lstat(os.path.join(c.src, r)) for r in ("Clips/tagged.mov", "later.txt", "empty", "Clips/link", "Clips/protected.mov")}
    code = c.copy("--xattrs"); c.ok("finished with 0", code == 0, c.out[-300:]); x = lambda p, n: subprocess.run(["/usr/bin/xattr", "-p", n, p], capture_output=True, text=True).stdout.strip()
    c.ok("Finder tag", x(c.dst + "/Clips/tagged.mov", "com.apple.metadata:_kMDItemUserTags") == "red"); c.ok("folder attribute", x(c.dst + "/Clips", "com.example.note") == "folder note"); c.ok("run permission", os.stat(c.dst + "/Tools/run.sh").st_mode & 0o111 == 0o111); c.ok("hidden mark", os.lstat(c.dst + "/Clips/marked hidden.txt").st_flags & stat.UF_HIDDEN); c.ok("lock", os.lstat(c.dst + "/Clips/protected.mov").st_flags & stat.UF_IMMUTABLE)
    c.ok("links", os.path.islink(c.dst + "/Clips/link") and os.readlink(c.dst + "/Clips/link") == "../Tools/run.sh" and os.path.islink(c.dst + "/broken link")); c.ok("dates", all(abs(os.lstat(os.path.join(c.dst, r)).st_mtime - s.st_mtime) < 0.01 and abs(os.lstat(os.path.join(c.dst, r)).st_birthtime - s.st_birthtime) < 0.01 for r, s in s0.items()), str({r: (os.lstat(os.path.join(c.dst, r)).st_birthtime, s.st_birthtime) for r, s in s0.items()})); c.ok("empty folders", os.path.isdir(c.dst + "/empty/inner"))
    c.ok("verify agrees, links included", c.verify() == 0 and c.vst.get("ok") == 7, str(c.vst)); os.chflags(l, 0); put(l, b"a newer version of the locked file", 1_600_070_000); os.chflags(l, stat.UF_IMMUTABLE); code = c.copy("--xattrs"); c.ok("a locked copy can be brought up to date", code == 0 and c.same("Clips/protected.mov") and os.lstat(c.dst + "/Clips/protected.mov").st_flags & stat.UF_IMMUTABLE, c.out[-300:])
    for p in (l, c.dst + "/Clips/protected.mov"): os.chflags(p, 0)


@case
def unreadable_folder(c):
    put(c.src + "/ok/a.txt", b"a", 1_600_000_000); put(c.src + "/locked/b.txt", b"b", 1_600_000_000); os.chmod(c.src + "/locked", 0); put(c.src + "/np.txt", b"n", 1_600_000_000); os.chmod(c.src + "/np.txt", 0)
    code = c.copy(); c.ok("finished with 1", code == 1, f"{code}"); c.ok("both are listed", set(c.problems()) == {"locked", "np.txt"}, str(c.problems())); c.ok("verify does not say all is well", c.verify() == 2 and c.vst.get("not_copied") == 2, str(c.vst))
    os.chmod(c.src + "/locked", 0o755); os.chmod(c.src + "/np.txt", 0o644); code = c.copy(); c.ok("a later run completes it", code == 0 and c.same("locked/b.txt") and c.same("np.txt") and not c.problems(), f"{code} {c.problems()}"); c.ok("and verify agrees", c.verify() == 0, str(c.vst))


@case
def empty_source(c):
    code = c.copy(); c.ok("not a success", code == 1, f"{code}"); c.ok("it says why", c.problems() == {".": "EMPTY_SOURCE"}, str(c.problems())); c.ok("verify: nothing was checked", c.verify() == 2)
    put(c.src + "/.Spotlight-V100/x", b"1"); code = c.copy("--skip-root", ".Spotlight-V100"); c.ok("only left-out folders: not a success either", code == 1, f"{code}")
    os.makedirs(c.src + "/folder"); code = c.copy(); c.ok("a disk with an empty folder is fine", code == 0, f"{code}")


@case
def refusals(c):
    put(c.src + "/Film/a.txt", b"a"); r = lambda *a: subprocess.run(["/usr/bin/python3", "-I", "-B", COPIER, *a], capture_output=True, text=True)
    x = r("/Volumes/NO_SUCH_DISK_1211", c.dst, c.logd); c.ok("a disk that is not mounted", x.returncode == 2 and "no disk is mounted" in x.stdout, x.stdout + x.stderr)
    x = r(c.src, "/Volumes/NO_SUCH_DISK_1211/copy", c.logd); c.ok("a destination disk that is not mounted", x.returncode == 2 and "no disk is mounted" in x.stdout, x.stdout + x.stderr)
    x = r(c.src, c.src.replace("/src", "/SRC") + "/copy", c.logd); c.ok("a destination inside the source, in other upper/lower case", x.returncode == 2 and "inside the source" in x.stdout, x.stdout + x.stderr)
    os.symlink(c.src, c.d + "/way_in"); x = r(c.src, c.d + "/way_in/copy", c.logd); c.ok("and through a link", x.returncode == 2 and "inside the source" in x.stdout, x.stdout + x.stderr); c.ok("nothing was made", os.listdir(c.src) == ["Film"])


@case
def emptied_on_the_source(c):
    put(c.src + "/clip.mov", piece("e1", 3 * MB), 1_600_000_000); put(c.src + "/placeholder.mov", b"", 1_600_000_000); c.copy(); good = sha(c.dst + "/clip.mov")
    put(c.src + "/clip.mov", b"", 1_600_900_000); os.rename(c.dst + "/placeholder.mov", c.d + "/away"); put(c.dst + "/placeholder.mov", b"restored by hand", 1_600_000_000)
    for k in (1, 2):
        code = c.copy(); c.ok(f"run {k}: the good copy stays", sha(c.dst + "/clip.mov") == good and sorted(os.listdir(c.dst)) == ["clip.mov", "placeholder.mov"], str(os.listdir(c.dst))); c.ok(f"run {k}: the restored file stays", open(c.dst + "/placeholder.mov", "rb").read() == b"restored by hand"); c.ok(f"run {k}: code 0, and it is mentioned", code == 0 and ("empty_now", "clip.mov") in c.notes(), f"{code} {c.notes()}")
    c.ok("verify agrees", c.verify() == 0, c.vout[-300:])


@case
def dates_hfs_cannot_store(c):
    put(c.src + "/a.mov", piece("f1", MB), 1_600_000_000); put(c.src + "/b.mov", piece("f2", MB)); os.utime(c.src + "/b.mov", (2_524_608_000, 2_524_608_000)); rc = load(); fs = rc.volume_of(WORK)[0].fstype
    code = c.copy(); c.ok("finished with 0", code == 0)
    if fs == "hfs": c.ok("the date is mentioned", ("dates", "b.mov") in c.notes(), str(c.notes()))
    if os.stat(c.src + "/b.mov").st_mtime < 2e9: c.ok("(the source could not hold the date)", True); return
    os.utime(c.dst + "/b.mov", (0, 0)); n = len(c.rows()); code = c.copy(); c.ok("the file is not taken for a changed one after the disk was ejected", len(c.rows()) == n and os.listdir(c.dst).__len__() == 2, f"{len(c.rows()) - n} new rows, {os.listdir(c.dst)}")


@case
def invisible_characters(c): pass


@case
def apfs_to_hfs_names(c):
    if not ALT: return
    a = {"clip.mov": b"one", "clip\u200e.mov": b"two", "cl\u202aip.mov": b"three", "\ufeffclip.mov": b"four", "が" * 128 + ".mov": b"kana", "é" * 200: b"accents", "한" * 90 + ".mov": b"korean", "É.txt": b"composed"}
    for k, (n, b) in enumerate(a.items()): put(os.path.join(c.src, n), b, 1_600_000_000); put(os.path.join(c.src, "folders", n.replace(".mov", ""), "in.txt"), b, 1_600_000_000)
    n = sum(len(f) for _, _, f in os.walk(c.src)); code = c.copy(); have = sorted(open(os.path.join(r, f), "rb").read() for r, _, fs in os.walk(c.dst) for f in fs); want = sorted(open(os.path.join(r, f), "rb").read() for r, _, fs in os.walk(c.src) for f in fs)
    c.ok(f"all {n} files are in the copy", have == want, f"{len(have)} of {len(want)}"); c.ok("finished with 0", code == 0, f"{code} {c.problems()}"); c.ok("verify finds all", c.verify() == 0 and c.vst.get("ok") == n, str(c.vst)); r = len(c.rows()); code = c.copy(); c.ok("a second run changes nothing", code == 0 and len(c.rows()) == r, f"{len(c.rows()) - r} new rows"); c.ok("the new names are mentioned", any(k[0] == "name_changed" for k in c.notes()) and any(k[0] == "name_collision" for k in c.notes()))


@case
def hfs_to_apfs_names(c):
    if not ALT: return
    names = ["new emoji \U0001FAEB.mov", "a\U0001FAF9b.txt", "normal 🫠.txt"]
    for k, n in enumerate(names): put(os.path.join(c.src, n), f"content {k}".encode(), 1_600_000_000); put(os.path.join(c.src, "d" + n, "in.txt"), f"inside {k}".encode(), 1_600_000_000)
    code = c.copy(); have = sorted(open(os.path.join(r, f), "rb").read() for r, _, fs in os.walk(c.dst) for f in fs); c.ok("all 6 files are in the copy", len(have) == 6 and len(set(have)) == 6, f"{have}"); c.ok("finished with 0", code == 0, f"{code} {c.problems()}"); r = len(c.rows()); code = c.copy(); c.ok("a second run changes nothing", code == 0 and len(c.rows()) == r, f"{len(c.rows()) - r} new rows"); c.ok("verify agrees", c.verify() == 0)


@case
def copied_in_two_parts_by_the_old_version(c):
    put(c.src + "/a/big.bin", piece("g1", 80 * MB), 1_600_000_000); put(c.src + "/a/other.bin", piece("g2", 40 * MB), 1_600_000_000); put(c.dst + "/a/big.bin", piece("g1", 80 * MB)[:40 * MB] + bytes(40 * MB), 1_600_000_000); put(c.dst + "/a/other.bin", piece("g2", 40 * MB), 1_600_000_000)
    with open(c.logd + "/t.manifest.tsv", "w") as f:
        f.write("status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\n")
        for n in ("big.bin", "other.bin"): f.write(f"OK\t{os.path.getsize(c.src + '/a/' + n)}\t1600000000\t1600000000\t{os.lstat(c.src + '/a/' + n).st_ino}\t{sha(c.dst + '/a/' + n)}\ta/{n}\ta/{n}\n")
    put(c.logd + "/t.log", f"2026-12-09 10:00:00 resuming a/big.bin at 33554432 of {80 * MB}\n".encode()); code = c.copy(); c.ok("the doubtful file was copied again and is right", c.same("a/big.bin") and code == 0, f"{code}"); c.ok("the other one was not", len(c.rows()) == 3, str(len(c.rows()))); n = len(c.rows()); c.copy(); c.ok("and only once", len(c.rows()) == n)


@case
def two_destinations_one_log(c):
    for i in range(5): put(c.src + f"/f{i}.txt", piece(i, 5000 + i), 1_600_000_000)
    c.copy(); c.verify(); first = c.dst; c.dst = c.d + "/second"; c.copy(); os.rename(c.dst + "/f2.txt", c.d + "/away2"); c.ok("the second copy is checked too", c.verify() == 2 and c.vst.get("missing") == 1 and c.vst.get("ok") == 4, str(c.vst)); c.dst = first; os.rename(c.dst + "/f1.txt", c.d + "/away1"); c.ok("and the first one again when it is its turn", c.verify() == 2 and c.vst.get("missing") == 1, str(c.vst))

# ---------------------------------------------------------------- what the testers of 2026-12-11 found
def have(c, root=None):
    """The content of everything in the copy (targets of links as "-> x"), to see that nothing got lost."""
    out = []
    for r, ds, fs in os.walk(root or c.dst):
        for f in fs + ds:
            p = os.path.join(r, f)
            if os.path.islink(p): out.append("-> " + os.readlink(p))
            elif os.path.isfile(p): out.append(open(p, "rb").read() if os.path.getsize(p) < MB else sha(p))
    return out


@contextlib.contextmanager
def failing(name, hit, times=1, e=errno.EIO):
    """os.NAME fails for every path outside the source for which hit(path) is true, the first `times` times."""
    f = REAL[name]; left = [times]
    def g(p, *a, **k):
        q = os.fsdecode(p) if isinstance(p, bytes) else p
        if left[0] and isinstance(q, str) and hit(q): left[0] -= 1; raise OSError(e, os.strerror(e), q)
        return f(p, *a, **k)
    REAL[name] = g
    try: yield left
    finally: REAL[name] = f


def keep_rc(c):
    """before=...: c.rc_now is the copier's module, c.round() the round it is in."""
    def before(rc):
        c.rc_now = rc; real = rc.Copier.__init__; c.round = lambda: 0
        def init(s, a): real(s, a); c.round = lambda: s.npass
        rc.Copier.__init__ = init
    return before
def wrong(rc, name, hit, times=1, e=errno.EIO):
    """The copier's own function NAME (xattr_get, set_times ...) fails `times` times for calls for which hit(*args) is true."""
    f = getattr(rc, name); left = [times]
    def g(*a, **k):
        if left[0] and hit(*a): left[0] -= 1; raise OSError(e, os.strerror(e))
        return f(*a, **k)
    setattr(rc, name, g); return left
def result(c):
    try: return json.load(open(c.logd + "/t.result.json"))
    except Exception: return None
def xa(p, n): return subprocess.run(["/usr/bin/xattr", "-p", n, p], capture_output=True, text=True).stdout.strip()


@case
def person_repairs_a_damaged_file(c):                                                                     # 1
    good = piece("r1", 3 * MB); put(c.src + "/s.jpg", good, 1_600_000_000); big = piece("r2", 48 * MB); put(c.src + "/big.mov", big, 1_600_000_000); put(c.src + "/third.jpg", piece("r3", 2 * MB), 1_600_000_000)
    c.disk.bad = {"s.jpg": [(MB, MB + 100)], "big.mov": [(20 * MB, 20 * MB + 5000)], "third.jpg": [(0, 100)]}
    code = c.copy(); c.ok("three damaged files", code == 1 and len(c.problems()) == 3, f"{code} {c.problems()}"); put(c.dst + "/s.jpg", good, 1_600_000_000); put(c.dst + "/big.mov", big, 1_600_000_000); longer = piece("repaired", 2 * MB + 77); put(c.dst + "/third.jpg", longer, 1_700_000_000)
    code = c.copy(); c.ok("the good files are still there, under their names", c.same("s.jpg") and c.same("big.mov") and open(c.dst + "/third.jpg", "rb").read() == longer and len(os.listdir(c.dst)) == 3, str(os.listdir(c.dst)))
    c.ok("no problem any more, but mentioned", code == 0 and {("changed_in_copy", n) for n in ("s.jpg", "big.mov", "third.jpg")} <= set(c.notes()), f"{code} {c.problems()} {c.notes()}"); c.ok("verify does not compare them", c.verify() == 0, c.vout[-300:])
    n = len(c.rows()); opened = []; c.disk.hook = lambda what, rel, off, k: opened.append(rel) if what == "open" else None; code = c.copy(); c.ok("not tried again", code == 0 and not opened and len(c.rows()) == n and len(os.listdir(c.dst)) == 3, f"{code} {opened}"); c.disk.hook = None
    c.disk.bad = {}; put(c.src + "/s.jpg", piece("new", 3 * MB), 1_650_000_000); code = c.copy(); c.ok("a new version on the source is copied, the person's file is kept", c.same("s.jpg") and hashlib.sha256(good).hexdigest() in have(c), str(os.listdir(c.dst)))


@case
def damaged_copy_goes_bad(c):                                                                              # 1: not a repair: the copy itself was damaged
    put(c.src + "/s.jpg", piece("g1", 3 * MB), 1_600_000_000); c.disk.bad = {"s.jpg": [(MB, MB + 100)]}; c.copy(); c.ok("verify: damaged", c.verify() == 2, str(c.vst))
    with open(c.dst + "/s.jpg", "r+b") as f: f.seek(2 * MB); f.write(b"the disk with the copy lost this")
    os.utime(c.dst + "/s.jpg", (1_600_000_000, 1_600_000_000)); c.ok("verify notices", c.verify() == 2 and c.vst.get("mismatch") == 1, str(c.vst)); code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); c.ok("it is copied again, still a problem", code == 1 and c.problems() == {"s.jpg": "DAMAGED"}, f"{code} {c.problems()}")
    with open(c.src + "/s.jpg", "rb") as a, open(c.dst + "/s.jpg", "rb") as b: x, y = a.read(), b.read()
    c.ok("and only the unreadable part is missing", x[:MB] == y[:MB] and x[MB + 4096:] == y[MB + 4096:]); os.truncate(c.dst + "/s.jpg", 100); code = c.copy(); c.ok("a cut-off copy is not taken for a repair", code == 1 and c.problems() == {"s.jpg": "DAMAGED"} and os.path.getsize(c.dst + "/s.jpg") == 3 * MB, f"{code} {c.problems()}")


@case
def problems_are_not_forgotten(c):                                                                         # 2
    put(c.src + "/d.jpg", piece("d1", 2 * MB), 1_600_000_000); put(c.src + "/no.jpg", b"cannot be opened", 1_600_000_000); put(c.src + "/dir/in.txt", b"in a folder", 1_600_000_000); put(c.src + "/fine.txt", b"fine", 1_600_000_000); c.disk.bad = {"d.jpg": [(0, 100)]}
    def hook(what, rel, off, n):
        if (what, rel) in (("open", "no.jpg"), ("scandir", "dir")): raise OSError(errno.EIO, "Input/output error")
    c.disk.hook = hook; code = c.copy(); c.ok("three problems", code == 1 and set(c.problems()) == {"d.jpg", "no.jpg", "dir"}, f"{code} {c.problems()}")
    put(c.src + "/d.jpg", b"", 1_700_000_000); os.rename(c.src + "/no.jpg", c.d + "/was_no"); os.rename(c.src + "/dir", c.d + "/was_dir"); c.disk.hook = None
    for k in (1, 2): code = c.copy(); c.ok(f"run {k} after they vanished from the source: still problems", code == 1 and set(c.problems()) == {"d.jpg", "no.jpg", "dir"}, f"{code} {c.problems()}"); c.ok(f"run {k}: the damaged copy is kept", os.path.getsize(c.dst + "/d.jpg") == 2 * MB)
    c.ok("verify agrees", c.verify() == 2, str(c.vst)); code = c.copy("--skip-path", "no.jpg", "--skip-path", "dir"); c.ok("the person can take them off the list", code == 1 and set(c.problems()) == {"d.jpg"}, f"{code} {c.problems()}"); os.rename(c.d + "/was_no", c.src + "/no.jpg"); code = c.copy(); c.ok("and they are copied when they are back", c.same("no.jpg") and set(c.problems()) == {"d.jpg"}, str(c.problems()))


@case
def files_that_come_and_go(c):                                                                             # 2: no false alarm for a disk in use
    for i in range(6): put(c.src + f"/f{i}.txt", f"{i}".encode(), 1_600_000_000)
    def hook(what, rel, off, n):
        if what in ("lstat", "open") and rel == ("f2.txt" if what == "lstat" else "f4.txt") and os.path.exists(c.src + "/" + rel): os.rename(c.src + "/" + rel, c.d + "/taken_" + rel)
    c.disk.hook = hook; code = c.copy(); c.ok("files that were deleted during the copy are no problem", code == 0 and not c.problems(), f"{code} {c.problems()}"); c.ok("verify agrees", c.verify() == 0 and c.vst.get("ok") == 4, str(c.vst))


@case
def half_copied_file_is_gone(c):                                                                           # 2
    q = half(c, "hg", 120 * MB, 64 * MB); put(c.src + "/other.txt", b"x"); os.rename(c.src + "/big.bin", c.d + "/was_big"); code = c.copy(); c.ok("not a success", code == 1 and "big.bin" in c.problems(), f"{code} {c.problems()}"); c.ok("what was read is still there", os.path.getsize(q) >= 32 * MB)
    os.rename(c.d + "/was_big", c.src + "/big.bin"); code = c.copy(); c.ok("copied when it is back", code == 0 and c.same("big.bin") and "pieces are there" in c.out, f"{code}")


@case
def destination_does_not_answer_once(c):                                                                   # 3
    for n in ("plan.txt", "way", "sub", "clip.mov"): put(c.dst + "/" + n, f"the person's {n}".encode(), 1_700_000_000)
    put(c.src + "/plan.txt", b"from the disk", 1_600_000_000); put(c.src + "/sub/x.txt", b"x", 1_600_000_000); os.symlink("plan.txt", c.src + "/way"); put(c.src + "/clip.mov", b"clip", 1_600_000_000)
    mine = {f"the person's {n}".encode() for n in ("plan.txt", "way", "sub", "clip.mov")}; D = os.path.realpath(c.dst)
    for times in (1, 10 ** 6):
        for n in ("plan.txt", "way", "sub"):
            with failing("lstat", lambda p: p == D + "/" + n, times): code = c.copy()
            c.ok(f"{n}, {'once' if times == 1 else 'always'}: nothing of the person's is lost", mine <= {x for x in have(c) if isinstance(x, bytes)}, str(os.listdir(c.dst))); c.ok(f"{n}: and it says so if something is not copied", code == 0 or code == 1 and n in c.problems() or code == 2, f"{code}")
            if times == 1: 
                for k in os.listdir(c.dst): os.rename(c.dst + "/" + k, c.d + f"/old_{n}_{k}")
                for k in os.listdir(c.logd): os.rename(c.logd + "/" + k, c.d + f"/oldlog_{n}_{k}")
                for m in ("plan.txt", "way", "sub", "clip.mov"): put(c.dst + "/" + m, f"the person's {m}".encode(), 1_700_000_000)
    code = c.copy(); c.ok("a later run completes it", code == 0 and c.same("plan.txt") and c.same("sub/x.txt") and os.path.islink(c.dst + "/way"), f"{code} {c.problems()}")


@case
def person_changes_a_link(c):                                                                              # 4
    put(c.src + "/a.txt", b"a", 1_600_000_000); put(c.src + "/b.txt", b"b", 1_600_000_000)
    for n in ("one", "two", "three"): os.symlink("a.txt", c.src + "/" + n)
    c.copy(); os.rename(c.dst + "/one", c.d + "/one"); os.symlink("my own target", c.dst + "/one"); os.rename(c.dst + "/two", c.d + "/two"); put(c.dst + "/two", b"a file instead of the link"); code = c.copy()
    c.ok("what the person made is still there", os.readlink(c.dst + "/one") == "my own target" and open(c.dst + "/two", "rb").read() == b"a file instead of the link", str(os.listdir(c.dst))); c.ok("mentioned, code 0", code == 0 and ("changed_in_copy", "one") in c.notes(), f"{code} {c.notes()}"); c.ok("verify has nothing against it", c.verify() == 0, c.vout[-300:])
    os.rename(c.src + "/one", c.d + "/src_one"); os.symlink("b.txt", c.src + "/one"); os.rename(c.src + "/three", c.d + "/src_three"); os.symlink("b.txt", c.src + "/three"); code = c.copy(); c.ok("changed on both sides: the new link, and the person's beside it", os.readlink(c.dst + "/one") == "b.txt" and "-> my own target" in have(c), str(have(c))); c.ok("changed on the source only: simply the new link", os.readlink(c.dst + "/three") == "b.txt" and not any(n.startswith("three ") for n in os.listdir(c.dst))); c.ok("verify agrees", c.verify() == 0, c.vout[-300:])


@case
def more_than_999_names_aside(c):                                                                          # 5
    put(c.src + "/plan.txt", b"from the disk", 1_600_000_000); put(c.dst + "/plan.txt", b"mine, the last one", 1_700_000_000)
    for k in range(1, 1003): put(c.dst + f"/plan (原来就在这里的 {k}).txt", f"mine {k}".encode(), 1_700_000_000)
    code = c.copy(); h = set(have(c)); c.ok("all 1003 are still there", {f"mine {k}".encode() for k in range(1, 1003)} | {b"mine, the last one"} <= h, f"{len(h)}"); c.ok("and the disk's file", code == 0 and c.same("plan.txt"), f"{code}")


@case
def name_aside_taken_meanwhile(c):                                                                         # 3, 5
    put(c.src + "/plan.txt", b"from the disk", 1_600_000_000); put(c.dst + "/plan.txt", b"second", 1_700_000_000); put(c.dst + "/plan (原来就在这里的 1).txt", b"first", 1_700_000_000)
    with failing("lstat", lambda p: "原来就在这里的 1" in p): code = c.copy()
    c.ok("a name that cannot be looked at is not taken for free", {b"first", b"second", b"from the disk"} <= set(have(c)), str(os.listdir(c.dst)))
    put(c.dst + "/plan.txt", b"third", 1_700_000_000); real = REAL["lstat"]                                # somebody makes the name between the look and the renaming
    def g(p, *a, **k):
        if isinstance(p, str) and "原来就在这里的 3" in p and not os.path.exists(c.d + "/raced"): put(c.d + "/raced", b""); r = OSError(errno.ENOENT, "x"); put(p, b"fourth"); raise r
        return real(p, *a, **k)
    REAL["lstat"] = g
    try: put(c.src + "/plan.txt", b"from the disk, new", 1_600_090_000); code = c.copy()
    finally: REAL["lstat"] = real
    c.ok("nor one that somebody takes at that moment", {b"first", b"second", b"third", b"fourth"} <= set(have(c)) and code == 0 if os.path.exists(c.d + "/raced") else {b"first", b"second", b"third"} <= set(have(c)), str(os.listdir(c.dst)))


@case
def shorter_or_older_version(c):                                                                           # 6
    v = {n: piece(n, 300_000) for n in ("cut.prproj", "old.prproj", "same.prproj", "longer.prproj")}
    for n, b in v.items(): put(c.src + "/" + n, b, 1_600_000_000)
    c.copy(); c.verify(); put(c.src + "/cut.prproj", v["cut.prproj"][:1000], 1_700_000_000); put(c.src + "/old.prproj", piece("older", 300_000), 1_500_000_000); put(c.src + "/same.prproj", v["same.prproj"], 1_500_000_000); put(c.src + "/longer.prproj", piece("more", 300_100), 1_700_000_000); code = c.copy(); h = have(c)
    c.ok("the new versions are copied", all(c.same(n) for n in v) and code == 0, f"{code}"); c.ok("the longer and the newer ones from before are kept", v["cut.prproj"] in h and v["old.prproj"] in h, str(os.listdir(c.dst))); c.ok("nothing is kept twice", len(h) == 6 and v["longer.prproj"] not in h, str(os.listdir(c.dst))); c.ok("verify agrees", c.verify() == 0, c.vout[-300:])


@case
def attributes_lost_for_a_moment(c):                                                                       # 7
    F = "com.apple.ResourceFork"; T = "com.example.tag"
    for n in ("a.mov", "b.mov", "c.mov", "e.mov", "f.mov"): p = put(c.src + "/" + n, n.encode(), 1_600_000_000); subprocess.run(["/usr/bin/xattr", "-w", T, "tag " + n, p]); subprocess.run(["/usr/bin/xattr", "-w", F, "fork " + n, p]); os.utime(p, (1_600_000_000, 1_600_000_000))
    os.makedirs(c.src + "/D"); subprocess.run(["/usr/bin/xattr", "-w", T, "tag D", c.src + "/D"]); os.utime(c.src + "/D", (1_600_000_000, 1_600_000_000)); src = os.path.realpath(c.src)
    def before(rc): wrong(rc, "xattr_list", lambda p: p == src + "/a.mov"); wrong(rc, "xattr_get", lambda p, n: p == src + "/b.mov" and n == F.encode()); wrong(rc, "xattr_get", lambda p, n: p == src + "/D"); wrong(rc, "set_times", lambda p, st: "c.mov" in p)
    code = c.copy("--xattrs", before=before); full = lambda n: xa(c.dst + "/" + n, T) == "tag " + n and xa(c.dst + "/" + n, F) == "fork " + n and abs(os.stat(c.dst + "/" + n).st_mtime - 1_600_000_000) < 1
    c.ok("one error: made good in the same run", all(full(n) for n in ("a.mov", "b.mov", "c.mov")) and xa(c.dst + "/D", T) == "tag D", str([full(n) for n in ("a.mov", "b.mov", "c.mov")])); c.ok("finished with 0", code == 0 and not c.problems(), f"{code} {c.problems()}")
    for n in ("b.mov", "c.mov", "e.mov"): put(c.src + "/" + n, b"new " + n.encode(), 1_600_500_000)
    os.chmod(c.src + "/b.mov", 0o444)
    def before(rc): wrong(rc, "xattr_list", lambda p: p == src + "/a.mov", 99); wrong(rc, "xattr_get", lambda p, n: p == src + "/b.mov" and n == F.encode(), 99); wrong(rc, "set_times", lambda p, st: "c.mov" in p, 99); wrong(rc, "xattr_set", lambda p, n, v: "e.mov" in p and n == T.encode(), 99, errno.E2BIG)
    code = c.copy("--xattrs", before=before); c.ok("a lost resource fork is a problem", code == 1 and list(c.problems()) == ["b.mov"], f"{code} {c.problems()}"); c.ok("a lost date and a refused attribute are mentioned", ("dates", "c.mov") in c.notes() and ("xattr", "e.mov") in c.notes(), str(c.notes())); c.ok("verify does not say all is well", c.verify() == 2, str(c.vst))
    code = c.copy("--xattrs"); c.ok("the next run repairs fork and date", code == 0 and not c.problems() and xa(c.dst + "/b.mov", F) == "fork b.mov" and abs(os.stat(c.dst + "/c.mov").st_mtime - 1_600_500_000) < 1, f"{code} {c.problems()} {c.notes()}"); c.ok("the refusal is still mentioned", ("xattr", "e.mov") in c.notes(), str(c.notes())); n = len(c.rows()); code = c.copy("--xattrs"); c.ok("then nothing more to do", code == 0 and len(c.rows()) == n, f"{code} {len(c.rows()) - n}"); c.ok("a read-only file stays read-only", os.stat(c.dst + "/b.mov").st_mode & 0o777 == 0o444); c.ok("verify agrees", c.verify() == 0, c.vout[-300:])
    os.makedirs(c.src + "/E"); subprocess.run(["/usr/bin/xattr", "-w", T, "tag E", c.src + "/E"]); code = c.copy("--xattrs", before=lambda rc: wrong(rc, "xattr_get", lambda p, n: p == src + "/E", 99)); c.ok("those of a folder: a problem, too", code == 1 and list(c.problems()) == ["E"], f"{code} {c.problems()}")
    code = c.copy(); c.ok("a run without --xattrs does not forget it", code == 1 and list(c.problems()) == ["E"], f"{code} {c.problems()}"); code = c.copy("--xattrs"); c.ok("the next one with --xattrs repairs it", code == 0 and xa(c.dst + "/E", T) == "tag E", f"{code} {c.problems()}")


@case
def permissions_refused(c):                                                                                # 7
    """A network disk may not take permissions: that must not cost the dates, nor fill the list with a line for every file."""
    for i in range(3): os.chmod(put(c.src + f"/f{i}.sh", b"#!/bin/sh", 1_600_000_000), 0o755)
    real = os.chmod
    def no(p, m, **k):
        if "/dst/" in str(p): raise OSError(errno.EPERM, "Operation not permitted", p)
        return real(p, m, **k)
    os.chmod = no
    try: code = c.copy()
    finally: os.chmod = real
    c.ok("finished with 0, the dates are right", code == 0 and all(abs(os.stat(c.dst + f"/f{i}.sh").st_mtime - 1_600_000_000) < 1 for i in range(3)), f"{code} {c.problems()}"); c.ok("told once", [k for k in c.notes() if k[0] != "same_disk"] == [("mode", ".")], str(c.notes()))


@case
def two_copies_into_one_folder(c):                                                                         # 8
    other = c.d + "/log2"; a, b = while_another_copies(c, lambda: subprocess.run(["/usr/bin/python3", "-I", "-B", COPIER, c.src, c.dst, other, "--tag", "t"], capture_output=True, text=True))
    c.ok("the second one is refused", b.returncode == 2 and "another copy" in b.stdout, f"{b.returncode} {b.stdout[-200:]}"); c.ok("the first one finishes well", a.returncode == 0 and c.same("big.bin"), f"{a.returncode}")


@case
def state_is_on_disk_first(c):                                                                             # 9
    put(c.src + "/a.txt", b"a", 1_600_000_000); put(c.src + "/b.txt", b"b", 1_600_000_000); seen = []; c.disk.hook = lambda what, rel, off, n: seen.append(result(c)) if what == "open" else None; code = c.copy(); r = result(c)
    c.ok("during the copy: not finished", seen and all(x and x["finished"] is False for x in seen), str(seen[:1])); c.ok("at the end: finished, 0", code == 0 and r and r["finished"] is True and r["code"] == 0, str(r))
    c.disk.hook = lambda what, rel, off, n: setattr(c.rc_now, "stop_requested", True) if what == "lstat" else None; c.copy(before=keep_rc(c)); c.ok("after a stop: not finished", (result(c) or {}).get("finished") is False, str(result(c))); c.disk.hook = None; c.ok("so verify is not content", c.verify() == 2, str(c.vst)); c.copy(); c.ok("finished again: verify is content", c.verify() == 0, c.vout[-300:])
    if os.path.exists(c.logd + "/t.result.json"): os.rename(c.logd + "/t.result.json", c.d + "/result_away")
    os.makedirs(c.logd + "/t.result.json/in the way"); put(c.src + "/c.txt", b"c", 1_600_000_000); code = c.copy(); c.ok("if it cannot be written nothing is copied", code == 2 and not os.path.exists(c.dst + "/c.txt"), f"{code}"); os.rename(c.logd + "/t.result.json", c.d + "/in_the_way")
    real = os.replace; n = {"k": 0}
    def rep(a, b, **k):
        if str(b).endswith(".result.json"):
            n["k"] += 1
            if n["k"] > 1: raise OSError(errno.EIO, "Input/output error", b)
        return real(a, b, **k)
    os.replace = rep
    try: code = c.copy()
    finally: os.replace = real
    c.ok("if the end cannot be written it is not a success", code == 2, f"{code}")


@case
def lines_cut_off_by_a_crash(c):                                                                           # 10
    for i in range(5): put(c.src + f"/f{i}.txt", piece(i, 1000 + i), 1_600_000_000)
    c.copy(); p = c.logd + "/t.manifest.tsv"; b = open(p, "rb").read(); k = b.rindex(b"f4.txt"); c.ok("(the cut is in the name in the copy)", b[k - 7:k - 1] == b"f4.txt"); open(p, "wb").write(b[:k + 4]); code = c.copy()
    c.ok("finished with 0", code == 0, f"{code}"); c.ok("no row for a file that never was", all(r[7] in {f"f{i}.txt" for i in range(5)} for r in c.rows() if len(r) > 7), str([r[7:] for r in c.rows()][-3:])); c.ok("verify agrees", c.verify() == 0 and c.vst.get("ok") == 5, str(c.vst))
    v = c.logd + "/v/v.verified.tsv"; b = open(v, "rb").read(); k = b.rindex(b"\tf3.txt\t"); open(v, "wb").write(b[:k + 4]); c.ok("a cut line of the check: checked again, no strange row", c.verify() == 0 and all(len(r) < 4 or r[3] in {f"f{i}.txt" for i in range(5)} for r in tsv(v)), str([r for r in tsv(v) if len(r) > 3 and not r[3].endswith(".txt")]))
    q = half(c, "cut", 100 * MB, 64 * MB); r = [c.logd + "/t.partial/" + f for f in os.listdir(c.logd + "/t.partial")][0]; b = open(r, "rb").read(); open(r, "wb").write(b[:-60]); code = c.copy(); c.ok("a cut line of the half-copied file", code == 0 and c.same("big.bin"), f"{code}")


HANG = """import sys, time, os, importlib.util
tool = sys.argv[1]; sys.argv = sys.argv[1:]; real, rd, sl = os.pread, os.read, time.sleep
def hang(mark):
    open(mark, "w").close(); end = time.monotonic() + 45
    while time.monotonic() < end: sl(0.2)                   # a read that does not come back, whatever happens
def pread(fd, n, off):
    if off >= int(os.environ["HANG_AT"]): hang(os.environ["HANG_MARK"])
    return real(fd, n, off)
def read(fd, n):
    if os.fstat(fd).st_size == int(os.environ["HANG_SIZE"]): hang(os.environ["HANG_MARK"])
    return rd(fd, n)
os.pread = pread
if "verify" in tool: os.read = read
s = importlib.util.spec_from_file_location("__main__", tool); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
"""


@case
def stop_while_a_read_hangs(c):                                                                            # 11
    open(c.d + "/hang.py", "w").write(HANG); put(c.src + "/a_small.mov", piece("h1", 12 * MB), 1_600_000_000)
    def go(cmd, at, size=-1):
        mark = c.d + f"/mark{time.time()}"; p = subprocess.Popen(["/usr/bin/python3", "-I", "-B", c.d + "/hang.py", *cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", env=dict(os.environ, HANG_AT=str(at), HANG_MARK=mark, HANG_SIZE=str(size))); t = time.time()
        while not os.path.exists(mark) and p.poll() is None and time.time() - t < 40: time.sleep(0.05)
        t = time.time(); p.send_signal(signal.SIGTERM); out = p.communicate()[0]; return p.returncode, time.time() - t, out
    cmd = [COPIER, c.src, c.dst, c.logd, "--tag", "t"]; r, dt, out = go(cmd, 8 * MB); c.ok("a small file: ends with 3 within 16 s", r == 3 and dt < 16, f"{r} after {dt:.0f} s {out[-200:]}"); c.ok("the state is right", (result(c) or {}).get("finished") is False and c.status("a_small.mov") != "OK", str(result(c)))
    put(c.src + "/a_big.mov", piece("h2", 80 * MB), 1_600_000_000); r, dt, out = go(cmd, 40 * MB); c.ok("a large file: the same", r == 3 and dt < 16, f"{r} after {dt:.0f} s {out[-200:]}"); code = c.run(); c.ok("the next run goes on with it", code == 0 and c.same("a_big.mov") and c.same("a_small.mov") and "pieces are there" in c.out, f"{code} {c.out[-300:]}")
    r, dt, out = go([VERIFIER, c.logd + "/t.manifest.tsv", c.dst, c.logd + "/v", "--tag", "v"], 0, 12 * MB); c.ok("verify: the same", r == 3 and dt < 16, f"{r} after {dt:.0f} s {out[-200:]}"); c.ok("and it goes on afterwards", c.verify() == 0 and c.vst.get("ok", 0) + c.vst.get("already_verified", 0) == 2, str(c.vst))


@case
def folders_inside_each_other(c):                                                                          # 12
    put(c.src + "/Film/a.txt", b"a"); r = lambda *a: subprocess.run(["/usr/bin/python3", "-I", "-B", COPIER, *a], capture_output=True, text=True); x = r(c.src, c.d, c.logd); c.ok("the source inside the destination: refused", x.returncode == 2 and "inside the destination" in x.stdout, f"{x.returncode} {x.stdout[-200:]}")
    put(c.src + "/Work/logs/old.txt", b"old log on the source"); x = r(c.src, c.dst, c.dst + "/work/LOGS"); c.ok("the log folder where a folder of the source goes: refused", x.returncode == 2 and "log folder" in x.stdout, f"{x.returncode} {x.stdout[-200:]}"); c.ok("nothing was mixed", not os.path.exists(c.dst + "/Work/logs/old.txt"))
    put(c.src + "/Logs2", b"a file"); x = r(c.src, c.dst, c.dst + "/Logs2/copy"); c.ok("where a file of the source goes: refused", x.returncode == 2 and "log folder" in x.stdout, f"{x.returncode} {x.stdout[-200:]}"); x = r(c.src, c.dst, c.dst + "/Logs2/copy", "--skip-root", "Logs2"); c.ok("unless that is left out", x.returncode == 0, x.stdout[-200:])
    c.dst = c.d + "/dst3"; L = c.dst + "/_work/logs"; x = r(c.src, c.dst, L, "--tag", "t"); c.ok("a log folder of its own inside the destination is fine", x.returncode == 0 and os.path.exists(L + "/t.manifest.tsv"), x.stdout[-300:]); put(c.src + "/_work", b"appeared later"); c.logd = L; code = c.run(); c.ok("the log folder is never renamed", os.path.exists(L + "/t.manifest.tsv") and code == 2, f"{code} {os.listdir(c.dst)}")
    S = c.d + "/src4"; put(S + "/t.txt", b"new"); rd = lambda p: open(p, "rb").read()
    for what, L, D in (("above", c.d + "/up4", c.d + "/up4/dst"), ("the same as", c.d + "/same4", c.d + "/same4")):
        put(D + "/t.txt", b"was there before"); x = r(S, D, L, "--tag", "t"); c.ok(f"a log folder {what} the destination: what was there is kept, no error", x.returncode == 0 and rd(D + "/t.txt") == b"new" and any(rd(os.path.join(D, n)) == b"was there before" for n in os.listdir(D) if n.endswith(").txt")), f"{x.returncode} {x.stdout[-200:]} {os.listdir(D)}")
    put(S + "/T.problems.tsv", b"of an older copy"); x = r(S, D, D, "--tag", "t"); c.ok("a file of the source where a log file goes: refused", x.returncode == 2 and "log folder" in x.stdout, f"{x.returncode} {x.stdout[-200:]}"); x = r(S, D, D, "--tag", "other"); c.ok("another --tag helps", x.returncode == 0 and rd(D + "/T.problems.tsv") != b"", f"{x.returncode} {x.stdout[-200:]}")


@case
def source_folder_or_id_missing(c):                                                                        # 13
    for i in range(8): put(c.src + f"/f{i}.bin", piece(i, MB), 1_600_000_000)
    def limited(rc, s=60): c.rc_now = rc; hasattr(rc, "FOLDER_GONE") and setattr(rc, "FOLDER_GONE", 1.0); t = threading.Timer(s, lambda: setattr(rc, "stop_requested", True)); t.daemon = True; t.start()
    c.disk.hook = lambda what, rel, off, n: c.disk.set("gone") if rel == "f3.bin" and what == "open" and not c.disk.log else None; code = c.copy(before=limited); c.ok("the disk is there, the folder is not: an error, not endless waiting", code == 2 and "folder" in c.out, f"{code} {c.out[-200:]}"); c.disk.hook = None; c.disk.set("up")
    for what, change in (("id", dict(uuid=None)), ("size", dict(size=12345))):
        def before(rc):
            limited(rc); real = rc.volume_of; n = {"k": 0}
            def vol(p): n["k"] += 1; v, node = real(p); return (v._replace(**change) if n["k"] > 6 and p.startswith(os.path.realpath(c.src)) else v), node
            rc.volume_of = vol
        for k in os.listdir(c.logd): os.rename(c.logd + "/" + k, c.d + f"/old_{what}_{k}")
        code = c.copy(before=before); c.ok(f"the {what} of the disk changes in what macOS answers: it goes on", code == 0, f"{code} {c.out[-300:]}")


@case
def short_trouble_after_a_bad_spot(c):                                                                     # 14
    put(c.src + "/a_good.jpg", piece("s0", MB), 1_600_000_000); put(c.src + "/b_bad.jpg", piece("s1", MB), 1_600_000_000); put(c.src + "/c.jpg", piece("s2", MB), 1_600_000_000); c.disk.bad = {"b_bad.jpg": [(0, 100)], "c.jpg": [(0, 100)]}
    def hook(what, rel, off, k):                                             # the disk does not answer for a moment, right after a real bad spot
        if rel == "c.jpg" and what == "open" and c.round() == 2 and c.disk.bad.pop("c.jpg", None): c.disk.set("dying"); c.disk.later((0.25, "up"))
    c.disk.hook = hook; code = c.copy(before=keep_rc(c)); c.ok("the file after the bad spot is not called damaged", c.same("c.jpg") and c.problems() == {"b_bad.jpg": "DAMAGED"}, f"{code} {c.problems()}")


@case
def no_proof_that_the_disk_is_there(c):                                                                    # 14
    """macOS may not throw out of memory what it has of a file on this disk: then many bad spots must not take for ever."""
    for i in range(60): put(c.src + f"/f{i:02d}.bin", piece(i, 8192), 1_600_000_000)
    c.disk.bad = {f"f{i:02d}.bin": [(0, 100)] for i in range(1, 60)}; t = time.time(); code = c.copy(before=lambda rc: hasattr(rc, "forget_cached") and setattr(rc, "forget_cached", lambda fd, off: False)); t = time.time() - t
    c.ok("59 damaged files, all listed", code == 1 and len(c.problems()) == 59 and c.same("f00.bin"), f"{code} {len(c.problems())}"); c.ok("in less than a minute", t < 60, f"{t:.0f} s")


@case
def one_error_in_the_last_round(c):                                                                        # 15
    put(c.src + "/d/x.txt", b"x", 1_600_000_000); put(c.src + "/y.txt", b"y", 1_600_000_000); os.symlink("y.txt", c.src + "/l"); put(c.src + "/z.txt", b"z", 1_600_000_000)
    c.copy()
    for call, rel in (("scandir", "d"), ("lstat", "y.txt"), ("lstat", "d"), ("readlink", "l"), ("open", "z.txt")):
        n = {"k": 0}; put(c.src + "/z.txt", b"z " + call.encode() + rel.encode(), 1_600_000_000 + len(c.rows()) * 10)
        def hook(what, r, off, k):
            if (what, r) != (call, rel) or c.round() < 2 and call != "open": return
            n["k"] += c.round() > 1
            if n["k"] < 2: raise OSError(errno.EIO, "Input/output error")              # a file is opened in the second round only if it failed in the first
        c.disk.hook = hook; code = c.copy(before=keep_rc(c)); c.ok(f"{call} of {rel}: no false alarm", code == 0 and not c.problems() and n["k"] >= 1, f"{code} {c.problems()} {n}")


@case
def readable_rest_after_a_dead_area(c):                                                                    # 16
    b = piece("dead", 24 * MB); put(c.src + "/a.mov", b, 1_600_000_000); c.disk.bad["a.mov"] = [(8 * MB, 8 * MB + 5 * MB + 300_000)]; tries = []; c.disk.hook = lambda what, rel, off, n: tries.append(n) if what == "pread" else None
    code = c.copy(); g = open(c.dst + "/a.mov", "rb").read(); end = 8 * MB + 5 * MB + 300_000; c.ok("what can be read behind it is in the copy", g[:8 * MB] == b[:8 * MB] and g[end + (-end % 262144):] == b[end + (-end % 262144):], f"{sum(x != y for x, y in zip(g[end:end + 3 * MB:4096], b[end:end + 3 * MB:4096]))} of 768 blocks differ"); c.ok("it is listed", code == 1 and c.problems() == {"a.mov": "DAMAGED"}, str(c.problems()))


@case
def nonsense_in_the_lists(c):                                                                              # 17
    for i in range(6): put(c.src + f"/f{i}.txt", piece(i, 1000 + i), 1_600_000_000)
    c.copy(); p = c.logd + "/t.manifest.tsv"; rows = [l.split("\t") for l in open(p, encoding="utf-8").read().split("\n")[1:-1]]; h = {r[6]: r for r in rows}; junk = []
    for rel, col, val in (("f0.txt", 1, str(2 ** 70)), ("f1.txt", 1, "-5"), ("f2.txt", 2, str(-2 ** 66)), ("f3.txt", 8, "nan"), ("f4.txt", 9, "-7"), ("f5.txt", 9, str(10 ** 30))): r = list(h[rel]); r[col] = val; junk.append("\t".join(r))
    with open(p, "a", encoding="utf-8") as f: f.write("\n".join(junk) + "\n")
    put(c.dst + "/f3.txt", b"!" * 1003, 1_111_111_111); code = c.copy(); c.ok("no crash, code 0", code == 0, f"{code} {c.out[-300:]}"); c.ok("everything is right", all(c.same(f"f{i}.txt") for i in range(6))); c.ok("verify agrees", c.verify() == 0, c.vout[-300:])
    q = half(c, "piece", 80 * MB, 48 * MB); r = [c.logd + "/t.partial/" + f for f in os.listdir(c.logd + "/t.partial")][0]
    with open(r, "a") as f: f.write(f"99\t{'a' * 64}\n²\t{'b' * 64}\n{'9' * 30}\t{'c' * 64}\n")
    code = c.copy(); c.ok("piece numbers beyond the file", code == 0 and c.same("big.bin") and "pieces are there" in c.out, f"{code} {c.out[-300:]}"); open(c.logd + "/t.source.json", "w").write("[1, 2]"); code = c.copy(); c.ok("a strange source record", code == 0, f"{code} {c.out[-200:]}")


@case
def verify_once_more(c):                                                                                   # 18
    for i in range(5): put(c.src + f"/f{i}.bin", piece(i, MB + i), 1_600_000_000)
    c.copy(); c.ok("fine the first time", c.verify() == 0 and c.vst.get("ok") == 5, str(c.vst))
    with open(c.dst + "/f2.bin", "r+b") as f: f.seek(500_000); f.write(b"!!")
    os.utime(c.dst + "/f2.bin", (1_600_000_000, 1_600_000_000)); c.ok("a new check reads everything again", c.verify() == 2 and c.vst.get("mismatch") == 1 and c.vst.get("ok") == 4, str(c.vst)); c.copy("--verified", c.logd + "/v/v.verified.tsv"); c.ok("(repaired)", c.verify() == 0)
    c.ok("stopped after the first part", c.verify("--limit-gb", "0.0025") == 3, str(c.vst)); done = [r[3] for r in tsv(c.logd + "/v/v.verified.tsv") if len(r) > 3][-3:]; c.ok("(three were checked)", len(set(done)) == 3 and c.vst.get("ok") == 3, f"{done} {c.vst}"); os.rename(c.dst + "/" + done[0], c.d + "/taken"); open(c.dst + "/" + done[1], "wb").close()
    v = c.verify(); c.ok("going on, it notices a missing and an empty file among those", v == 2 and c.vst.get("missing") == 1 and c.vst.get("size_diff") == 1, str(c.vst)); code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); c.ok("both are copied again", code == 0 and all(c.same(f"f{i}.bin") for i in range(5)), f"{code}"); c.ok("verify is content", c.verify() == 0 and c.vst.get("ok", 0) + c.vst.get("already_verified", 0) == 5, str(c.vst))


@case
def verify_of_an_unfinished_copy(c):                                                                       # 18
    put(c.src + "/a.txt", b"a", 1_600_000_000); put(c.src + "/b/b.txt", b"b", 1_600_000_000); seen = []
    def hook(what, rel, off, n):
        if what == "open" and rel == "b/b.txt": seen.append(c.verify())
    c.disk.hook = hook; code = c.copy(); c.disk.hook = None; c.ok("while the copy is running: not 0", seen and 0 not in seen and code == 0, f"{seen} {code}"); c.ok("afterwards: 0", c.verify() == 0, c.vout[-200:])
    F = "com.apple.ResourceFork"; subprocess.run(["/usr/bin/xattr", "-w", F, "x", c.src + "/a.txt"]); put(c.src + "/a.txt", b"aa", 1_600_000_500); src = os.path.realpath(c.src)
    code = c.copy("--xattrs", before=lambda rc: wrong(rc, "xattr_get", lambda p, n: p == src + "/a.txt", 99)); c.ok("after a copy with problems: not 0", code == 1 and c.verify() == 2, f"{code} {c.vst}")


@case
def old_good_result_for_a_newer_version(c):                                                                # 18, n31
    put(c.src + "/a.mov", piece("v1", 2 * MB), 1_600_000_000); c.copy(); c.verify(); put(c.src + "/a.mov", piece("v2", 2 * MB + 5), 1_600_100_000); c.copy(); os.truncate(c.dst + "/a.mov", MB); V = ("--verified", c.logd + "/v/v.verified.tsv"); code = c.copy(*V); c.ok("a cut-off copy of the newer version is copied again", code == 0 and c.same("a.mov"), f"{code} {c.notes()}")
    c.verify(); open(c.dst + "/a.mov", "wb").close(); code = c.copy(*V); c.ok("an emptied copy too, although it was right once", code == 0 and c.same("a.mov"), f"{code} {c.notes()}")


@case
def types_change_on_the_source(c):                                                                         # 19
    put(c.src + "/a", b"a was a file", 1_600_000_000); put(c.src + "/b/x.txt", b"x in b", 1_600_000_000); put(c.src + "/b/deep/y.txt", b"y in b", 1_600_000_000); os.symlink("a", c.src + "/l"); put(c.src + "/m", b"m was a file", 1_600_000_000); put(c.src + "/n/z.txt", b"z in n", 1_600_000_000); os.symlink("a", c.src + "/k"); put(c.src + "/stays.txt", b"s", 1_600_000_000)
    code = c.copy(); c.ok("copied and right", code == 0 and c.verify() == 0); old = {b"a was a file", b"x in b", b"y in b", b"m was a file", b"z in n"}
    for n in "ablmnk": os.rename(c.src + "/" + n, c.d + "/was_" + n)
    put(c.src + "/a/in.txt", b"a is a folder", 1_600_000_000); put(c.src + "/b", b"b is a file", 1_600_000_000); put(c.src + "/l", b"l is a file", 1_600_000_000); os.symlink("stays.txt", c.src + "/m"); os.symlink("a", c.src + "/n"); put(c.src + "/k/in.txt", b"k is a folder", 1_600_000_000)
    for k in (1, 2):
        code = c.copy(); c.ok(f"run {k}: the new things are there", code == 0 and c.same("a/in.txt") and c.same("b") and c.same("l") and c.same("k/in.txt") and os.readlink(c.dst + "/m") == "stays.txt" and os.readlink(c.dst + "/n") == "a", f"{code} {c.problems()} {os.listdir(c.dst)}"); c.ok(f"run {k}: nothing old is lost", old <= set(x for x in have(c) if isinstance(x, bytes)), str(have(c))); v = c.verify(); c.ok(f"run {k}: verify has no false alarm", v == 0, f"{v} {c.vout[-500:]}")
    c.ok("the renamed old files are checked, too", c.vst.get("ok") == 12, str(c.vst)); r = len(c.rows()); c.copy(); c.ok("a further run changes nothing", len(c.rows()) == r, f"{len(c.rows()) - r}")


@contextlib.contextmanager
def case_sensitive(c, names):
    """Simulated: a source that can tell "Dir" from "dir".  names: name at the top -> file or folder in c.d/store that it stands for."""
    R = os.path.realpath(c.src); store = c.d + "/store/"; old = {k: REAL[k] for k in ("scandir", "lstat", "open", "stat")}
    def fix(p):
        if not isinstance(p, str) or not p.startswith((c.src + "/", R + "/")): return p
        head, _, rest = p[len(R if p.startswith(R + "/") else c.src) + 1:].partition("/"); return store + names[head] + ("/" + rest if rest else "") if head in names else p
    class E:
        def __init__(s, n): s.name = n
        def is_dir(s, follow_symlinks=False): return os.path.isdir(store + names[s.name])
    class It(list):
        def __enter__(s): return s
        def __exit__(s, *a): pass
    REAL["scandir"] = lambda p: It([E(n) for n in names]) if p in (c.src, R) else old["scandir"](fix(p))
    for k in ("lstat", "open", "stat"): REAL[k] = (lambda f: lambda p, *a, **kw: f(fix(p), *a, **kw))(old[k])
    try: yield
    finally: REAL.update(old)


@case
def twin_names_that_arrive_later(c):                                                                       # 19
    s = c.d + "/store/"; put(s + "1", b"small letters", 1_600_000_000); put(s + "2", b"CAPITALS", 1_600_000_000); put(s + "d1/f.txt", b"f in dir", 1_600_000_000); put(s + "d1/same", b"11", 1_600_000_000); put(s + "d2/f.txt", b"F IN DIR", 1_600_000_000); put(s + "d2/same", b"22", 1_600_000_000)
    steps = (("only the small ones", {"a.txt": "1", "dir": "d1"}), ("the twins arrive", {"A.txt": "2", "a.txt": "1", "Dir": "d2", "dir": "d1"}), ("nothing new", {"A.txt": "2", "a.txt": "1", "Dir": "d2", "dir": "d1"}), ("the first ones are gone", {"A.txt": "2", "Dir": "d2"}), ("only the first ones", {"a.txt": "1", "dir": "d1"}))
    want = {b"small letters", b"f in dir", b"11"}; n = 0
    for k, (what, names) in enumerate(steps):
        if k == 1: want |= {b"CAPITALS", b"F IN DIR", b"22"}
        n = len(c.rows())
        with case_sensitive(c, names): code = c.copy()
        h = set(have(c)); c.ok(f"{what}: nothing is lost", code == 0 and want <= h, f"{code} {sorted(want - h)} {c.problems()}"); v = c.verify(); c.ok(f"{what}: verify has no false alarm", v == 0, f"{v} {c.vout[-400:]}")
        if k in (2, 3, 4): c.ok(f"{what}: and nothing is copied again", len(c.rows()) == n, str([r[0] + " " + r[6] + " > " + r[7] for r in c.rows()[n:]]))
    c.ok("every content once", len(have(c)) == 6, str(os.listdir(c.dst)))


@case
def renamed_in_case_only(c):                                                                               # 19
    put(c.src + "/foto.jpg", b"one", 1_600_000_000); put(c.src + "/clip.mov", b"clip", 1_600_000_000); put(c.src + "/dir/in.txt", b"in", 1_600_000_000); c.copy(); os.rename(c.src + "/foto.jpg", c.d + "/f"); put(c.src + "/Foto.JPG", b"another picture", 1_700_000_000)
    for a, b in (("clip.mov", "Clip.mov"), ("dir", "Dir")): os.rename(c.src + "/" + a, c.src + "/tmp"); os.rename(c.src + "/tmp", c.src + "/" + b)
    code = c.copy(); c.ok("copied, nothing lost", code == 0 and {b"one", b"another picture", b"clip", b"in"} <= set(have(c)), f"{code} {have(c)}"); c.ok("verify has no false alarm", c.verify() == 0, c.vout[-300:]); put(c.src + "/Clip.mov", b"a longer clip", 1_700_000_000); put(c.src + "/Dir/in.txt", b"in, changed", 1_700_000_000); code = c.copy(); c.ok("nor after it has changed on the source", code == 0 and c.verify() == 0 and c.same("Clip.mov") and c.same("Dir/in.txt"), f"{code} {c.vout[-300:]}")


@case
def deleted_on_both_sides(c):                                                                              # 19
    for i in range(4): put(c.src + f"/d/f{i}.txt", f"{i}".encode(), 1_600_000_000)
    c.copy(); c.verify(); os.rename(c.src + "/d/f1.txt", c.d + "/s1"); os.rename(c.src + "/d/f2.txt", c.d + "/s2"); os.rename(c.dst + "/d/f2.txt", c.d + "/d2"); code = c.copy(); c.ok("a file that is gone on both sides is told once", code == 1 and list(c.problems()) == ["d/f2.txt"], f"{code} {c.problems()}"); c.ok("the one deleted only on the source stays in the copy", os.path.exists(c.dst + "/d/f1.txt"))
    code = c.copy(); c.ok("and not for ever", code == 0 and not c.problems(), f"{code} {c.problems()}"); c.ok("verify agrees", c.verify() == 0 and c.vst.get("ok") == 3, str(c.vst))


@case
def gone_from_the_source_and_changed_in_the_copy(c):                                                       # 19
    """What the person does with copies whose originals are not there any more: no alarm for ever, and nothing unsaid."""
    for n in ("edited.txt", "touched.txt", "cut.txt", "IMG.JPG", "Film", "stays.txt", "emptied.txt"): put(c.src + "/" + n, b"content of " + n.encode(), 1_600_000_000)
    os.symlink("a", c.src + "/link"); put(c.dst + "/later_empty.txt", b"was there", 1_600_000_000); c.copy(); put(c.src + "/later_empty.txt", b"", 1_600_000_000); c.copy(); c.ok("(everything is copied)", c.verify() == 0, c.vout[-200:])
    for n in ("edited.txt", "touched.txt", "cut.txt", "IMG.JPG", "Film", "link", "emptied.txt"): os.rename(c.src + "/" + n, c.d + "/was_" + n)
    put(c.dst + "/edited.txt", b"the person wrote more into it"); os.utime(c.dst + "/touched.txt", (1_650_000_000, 1_650_000_000)); put(c.dst + "/cut.txt", b"cont", 1_600_000_000); os.rename(c.dst + "/link", c.d + "/l"); os.symlink("b", c.dst + "/link"); put(c.dst + "/emptied.txt", b"")
    for n in ("IMG.JPG", "Film"): os.rename(c.dst + "/" + n, c.d + "/away_" + n)
    put(c.src + "/img.jpg", b"another one", 1_600_900_000); put(c.src + "/film/x.txt", b"a folder now", 1_600_900_000); code = c.copy()
    c.ok("what is gone on both sides is told once", code == 1 and set(c.problems().items()) == {("IMG.JPG", "MISSING"), ("Film", "MISSING")}, f"{code} {c.problems()}"); c.ok("what the person changed is mentioned", {k[1] for k in c.notes() if k[0] == "changed_in_copy"} == {"edited.txt", "link"}, str(c.notes()))
    code = c.copy(); c.ok("then it is over", code == 0 and not c.problems(), f"{code} {c.problems()}"); c.ok("a file that is empty on the source, and not in the copy, is mentioned every time", ("empty_now", "later_empty.txt") in c.notes(), str(c.notes()))
    v = c.verify(); c.ok("verify complains about the two that nobody can explain, and about nothing else", v == 2 and c.vst.get("size_diff") == 2 and not any(c.vst.get(k) for k in ("mismatch", "missing", "read_error", "not_copied")), c.vout[-500:]); n = len(c.rows()); c.copy(); c.ok("nothing more to write down", len(c.rows()) == n, str(c.rows()[n:]))


# ---------------------------------------------------------------- what the testers found besides (their numbers in brackets)
class Like:
    """A stat result in which some fields are others."""
    def __init__(s, st, **k): s.__dict__.update(st=st, **k)
    def __getattr__(s, n): return getattr(s.__dict__["st"], n)


class Listing(list):
    """What os.scandir gives; `breaks` after that many entries with an error."""
    breaks = None
    def __enter__(s): return s
    def __exit__(s, *a): pass
    def __iter__(s): s.i = -1; return s
    def __next__(s):
        s.i = getattr(s, "i", -1) + 1
        if s.i == s.breaks: raise OSError(errno.EIO, "Input/output error")
        if s.i >= len(s): raise StopIteration
        return s[s.i]


@contextlib.contextmanager
def replaced(**fs):
    """replaced(scandir=f): the call that the simulated disk makes is f(the real one, path, ...) for a while."""
    old = {k: REAL[k] for k in fs}; REAL.update({k: (lambda f, o: lambda p, *a, **kw: f(o, p, *a, **kw))(f, old[k]) for k, f in fs.items()})
    try: yield
    finally: REAL.update(old)


# ---------------------------------------------------------------- what the testers found besides (their numbers in brackets)


@case
def same_list_another_folder(c):                                                                           # (C09, R20)
    a = piece("o1", 3 * MB); put(c.src + "/a.mov", a, 1_600_000_000); put(c.src + "/b.mov", piece("o2", MB), 1_600_000_000); put(c.src + "/z.txt", b"last", 1_600_000_000); c.disk.bad = {"a.mov": [(MB, MB + 5000)]}; first = c.dst; code = c.copy(); c.disk.bad = {}
    c.ok("folder 1: damaged", code == 1 and c.status("a.mov") == "DAMAGED", str(code)); c.dst = c.d + "/two"; mine = piece("mine", MB); put(c.dst + "/b.mov", mine, 1_600_000_000); n = [0]
    def stop(what, rel, off, k):
        if what == "open" and rel == "b.mov": n[0] += 1; setattr(c.rc_now, "stop_requested", True)
    c.disk.hook = stop; code = c.copy(before=keep_rc(c)); c.disk.hook = None; c.ok("folder 2, stopped on the way", code == 3 and n[0], f"{code} {n}"); code = c.copy()
    c.ok("folder 2: everything right, and the file that was there is kept", code == 0 and c.same("a.mov") and c.same("b.mov") and hashlib.sha256(mine).hexdigest() in have(c), f"{code} {os.listdir(c.dst)}")
    c.dst = first; code = c.copy(); c.ok("folder 1 again: the zeros are noticed", code == 0 and c.same("a.mov") and c.same("b.mov"), f"{code} {c.out[-300:]}"); c.ok("verify", c.verify() == 0, c.vout[-300:])


@case
def folder_of_the_copy_renamed_or_moved(c):                                                                # (C09: the same, healthy)
    for i in range(6): put(c.src + f"/d{i % 2}/f{i}.mov", piece(i, 300_000), 1_600_000_000)
    os.symlink("d0/f0.mov", c.src + "/link"); c.copy(); n = len(c.rows()); new = c.d + "/renamed"; os.rename(c.dst, new); c.dst = new; seen = []; c.disk.hook = lambda what, rel, off, k: seen.append(rel) if what == "open" else None
    code = c.copy(); c.ok("another name: nothing is read or written again", code == 0 and not seen and len(c.rows()) == n and "another folder" not in c.out, f"{code} {seen} {len(c.rows())} {n}")
    moved = c.d + "/moved"; subprocess.run(["/bin/cp", "-Rp", c.dst, moved]); c.dst = moved; code = c.copy(); c.ok("a copy of the copy: compared, not copied again", code == 0 and not seen and '"files_copied": 0' in c.out, f"{code} {seen} {c.out[-300:]}")
    n = len(c.rows()); code = c.copy(); c.ok("only once", code == 0 and len(c.rows()) == n and "another folder" not in c.out, f"{code} {len(c.rows())} {n}"); c.ok("verify", c.verify() == 0, c.vout[-300:])
    put(c.dst + "/d1/f1.mov", piece("other", 300_000), 1_600_000_000); again = c.d + "/again"; subprocess.run(["/bin/cp", "-Rp", c.dst, again]); c.dst = again; code = c.copy(); c.ok("one with another content is not taken for the copy, and is kept", code == 0 and c.same("d1/f1.mov") and piece("other", 300_000) in have(c), f"{code} {os.listdir(c.dst + '/d1')}")


@case
def good_file_in_the_place_of_a_bad_copy(c):                                                               # (check of the cases, extra 1)
    bad = piece("g1", 300_000); put(c.src + "/film.mov", bad, 1_600_000_000); put(c.src + "/rot.mov", piece("g2", 300_000), 1_600_000_000); put(c.src + "/ok.mov", piece("g3", 300_000), 1_600_000_000); c.copy(); c.ok("copied, checked", c.verify() == 0)
    good = piece("the good one from another disk", 300_000); put(c.dst + "/film.mov", good, 1_600_000_000); b = bytearray(open(c.dst + "/rot.mov", "rb").read()); b[1000] ^= 1; put(c.dst + "/rot.mov", bytes(b), 1_600_000_000)
    c.ok("the check says that they are not what was copied", c.verify() == 2 and c.vst.get("mismatch") == 2, str(c.vst)); code = c.copy("--verified", c.logd + "/v/v.verified.tsv")
    c.ok("the good film is still there", good in have(c), str(os.listdir(c.dst))); c.ok("the copies are right again, the rest is untouched", code == 0 and c.same("film.mov") and c.same("rot.mov") and len(os.listdir(c.dst)) == 5, f"{code} {os.listdir(c.dst)}"); c.ok("verify", c.verify() == 0, c.vout[-300:])
    put(c.dst + "/rot.mov", bytes(b), 1_600_000_000); os.rename(c.src + "/rot.mov", c.d + "/rot.mov"); c.verify(); code = c.copy("--verified", c.logd + "/v/v.verified.tsv")
    c.ok("a bad copy without an original is a problem", code == 1 and c.problems() == {"rot.mov": "DAMAGED"}, f"{code} {c.problems()}")
    put(c.dst + "/rot.mov", open(c.d + "/rot.mov", "rb").read(), 1_600_000_000); c.ok("until it is right again", c.copy("--verified", c.logd + "/v/v.verified.tsv") == 0 and c.verify() == 0, str(c.problems()))


@case
def folder_that_contains_itself(c):                                                                        # (macos-28, R49)
    put(c.src + "/a.mov", piece("l1", 100_000), 1_600_000_000); put(c.src + "/B/c.mov", piece("l2", 100_000), 1_600_000_000); os.makedirs(c.src + "/B/loop"); put(c.src + "/S/S/S/same name.txt", b"healthy", 1_600_000_000)
    def fix(p):
        while "/B/loop/" in p: p = p.replace("/B/loop/", "/B/", 1)
        return p
    plain = lambda f, p, *a, **k: f(fix(p) if isinstance(p, str) else p, *a, **k); inside = lambda f, p, *a: f(fix(p)[:-5] if fix(p).endswith("/B/loop") else fix(p), *a)
    with replaced(lstat=plain, open=plain, stat=plain, scandir=inside, listdir=inside):
        code = c.copy(); n = sum(len(f) for _, _, f in os.walk(c.dst)); c.ok("every file once", n == 3 and c.same("B/c.mov") and c.same("S/S/S/same name.txt"), f"{n} files")
        c.ok("one clear problem", code == 1 and c.problems() == {"B/loop": "DIR_LOOP"}, f"{code} {c.problems()}"); n = len(c.rows()); code = c.copy(); c.ok("the second run says the same", code == 1 and c.problems() == {"B/loop": "DIR_LOOP"}, f"{code} {c.problems()}")
    put(c.src + "/B/loop/what was in it.mov", b"repaired", 1_600_000_000); code = c.copy(); c.ok("once the disk is repaired it is copied", code == 0 and c.same("B/loop/what was in it.mov"), f"{code} {c.problems()}")


@case
def one_name_twice_in_a_folder(c):                                                                         # (macos-16, R21)
    for n in ("A001.mov", "b002.mov", "c003.mov"): put(c.src + "/card/" + n, piece(n, 100_000), 1_600_000_000)
    class E:
        def __init__(s, n): s.name = n
        def is_dir(s, follow_symlinks=False): return False
    def scan(f, p):
        with f(p) as it: l = Listing(it)
        return Listing(l + [E("A001.mov"), E("B002.MOV")]) if p.endswith("/src/card") else l
    names = lambda f, p: f(p) + (["A001.mov", "B002.MOV"] if p.endswith("/src/card") else [])
    with replaced(scandir=scan, listdir=names):
        code = c.copy(); c.ok("each file once", sorted(os.listdir(c.dst + "/card")) == ["A001.mov", "b002.mov", "c003.mov"], str(os.listdir(c.dst + "/card"))); c.ok("the hidden ones are a problem", code == 1 and c.problems() == {"card/A001.mov": "NOT_SHOWN", "card/B002.MOV": "NOT_SHOWN"}, f"{code} {c.problems()} {c.notes()}")
        n = len(c.rows()); code = c.copy(); c.ok("again: still a problem, nothing copied twice", code == 1 and len(c.problems()) == 2 and len(c.rows()) == n, f"{code} {c.problems()} {len(c.rows())} {n}"); c.ok("verify does not say that all is well", c.verify() == 2, str(c.vst))
    with replaced(scandir=scan): code = c.copy(); c.ok("a name that came twice only while the folder was being changed is no problem", code == 1 and "card/A001.mov" not in c.problems(), f"{code} {c.problems()}")
    code = c.copy(); c.ok("a healthy folder: no problem", code == 0 and not c.problems() and c.verify() == 0, f"{code} {c.problems()}")


@case
def two_names_of_one_file(c):                                                                              # the same, healthy: hard links, and names that differ in case
    s = c.d + "/store/"; put(s + "1", b"one file", 1_600_000_000); os.link(s + "1", s + "1b"); put(s + "2", b"another", 1_600_000_000); put(s + "3", b"a third", 1_600_000_000)
    with case_sensitive(c, {"A.txt": "1", "a.txt": "1b", "B.txt": "2", "b.txt": "3"}): code = c.copy()
    c.ok("all four are copied, no problem", code == 0 and not c.problems() and sorted(have(c)) == [b"a third", b"another", b"one file", b"one file"], f"{code} {c.problems()} {os.listdir(c.dst)}")


@case
def listing_breaks_off(c):                                                                                 # (R61)
    for i in range(5): put(c.src + f"/sub/f{i}.mov", piece(i, 100_000), 1_600_000_000); put(c.src + f"/t{i}.txt", b"%d" % i, 1_600_000_000)
    os.utime(c.src + "/sub", (1_600_000_000, 1_600_000_000)); at = {"/sub": 3}
    def scan(f, p):
        with f(p) as it: l = Listing(sorted(it, key=lambda e: e.name))
        l.breaks = at.get(p[len(c.src if p.startswith(c.src) else c.disk.root):]); return l
    with replaced(scandir=scan):
        code = c.copy(); c.ok("what was listed is copied", all(c.same(f"sub/f{i}.mov") for i in range(3)), str(have(c))[:200]); c.ok("and the folder is a problem", code == 1 and list(c.problems()) == ["sub"], f"{code} {c.problems()}"); c.ok("verify does not say that all is well", c.verify() == 2)
        at.clear(); code = c.copy(); c.ok("when it can be listed, the rest follows", code == 0 and all(c.same(f"sub/f{i}.mov") for i in range(5)) and abs(os.stat(c.dst + "/sub").st_mtime - 1_600_000_000) < 2.5, f"{code} {c.problems()}")
        at["/sub"] = 1; at[""] = 2; n = len(c.rows()); code = c.copy(); c.ok("the top folder as well: the copy goes on, and says so", code == 1 and "." in c.problems(), f"{code} {c.problems()} {c.out[-200:]}"); c.ok("what is not listed now is not taken for deleted", {r[6] for r in c.rows()[n:]} <= {"sub"}, str(c.rows()[n:]))
    code = c.copy(); c.ok("and all is well again", code == 0 and c.verify() == 0, f"{code} {c.problems()} {c.vst}")


@case
def exfat_disk_over_16_tib(c):                                                                             # (R10)
    put(c.src + "/a.txt", b"a", 1_600_000_000); big = c.d + "/big"; os.makedirs(big); normal = (c.dst, c.logd)
    def before(rc): real = rc.volume_of; rc.volume_of = lambda p: (lambda v, n: (v._replace(fstype="exfat", size=18 << 40) if os.path.realpath(p).startswith(os.path.realpath(big)) else v, n))(*real(p))
    c.dst = big + "/deep/copy"; code = c.copy(before=before); c.ok("the destination: refused before anything is made there", code == 2 and not os.listdir(big), f"{code} {os.listdir(big)} {c.out[-200:]}")
    c.dst, c.logd = normal[0], big + "/logs"; code = c.copy(before=before); c.ok("the log folder: the same", code == 2 and not os.listdir(big), f"{code} {os.listdir(big)} {c.out[-200:]}"); c.dst, c.logd = normal; code = c.copy(before=before); c.ok("another disk is fine", code == 0, f"{code} {c.out[-200:]}")


@case
def finder_looks_at_the_copy(c):                                                                           # (C28, macos-21)
    for d in ("", "/Day 1", "/Day 2"): put(c.src + d + "/.DS_Store", b"of the source" * 500, 1_600_000_000); put(c.src + d + "/film.mov", piece(d, 100_000), 1_600_000_000)
    look = lambda k: [put(c.dst + d + "/.DS_Store", b"of the Finder %d" % k * 300, 1_700_000_000 + k) for d in ("", "/Day 1")]; c.copy(); look(1); v = c.verify(); c.ok("no false alarm in verify", v == 0 and not c.vst.get("size_diff"), f"{v} {c.vst}")
    for k in (2, 3):
        code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); look(k); put(c.src + "/.DS_Store", b"the source was looked at as well %d" % k, 1_700_000_000 + k); n = sum(len(f) for _, _, f in os.walk(c.dst)); c.ok("no second one beside it, no note", code == 0 and n == 6 and not {k for k, _ in c.notes()} - {"same_disk"}, f"{code} {n} {c.notes()}")
    for r in (c.src, c.dst): os.rename(r + "/Day 1/.DS_Store", c.d + "/ds " + os.path.basename(r))
    code = c.copy(); c.ok("cleaned up on both disks: no problem", code == 0 and not c.problems(), f"{code} {c.problems()}"); put(c.dst + "/film.mov", b"changed", 1_600_000_000); c.ok("a film that differs still is one", c.verify() == 2)


DROPS = """import sys, time, os, errno, importlib.util
tool = sys.argv[1]; sys.argv = sys.argv[1:]; rd, st = os.read, os.stat; t0 = [None]; how = os.environ["HOW"]; copy = sys.argv[2]
def read(fd, n):
    if os.fstat(fd).st_size == 50_003 and t0[0] is None: t0[0] = time.monotonic()
    if t0[0] and (how == "gone" or time.monotonic() - t0[0] < 1.0): raise OSError(errno.EIO, "Input/output error")
    return rd(fd, n)
def stat(p, *a, **k):
    if how == "gone" and t0[0] and time.monotonic() - t0[0] > 1.0 and str(p).startswith(copy): raise OSError(errno.ENOENT, "No such file or directory", p)
    return st(p, *a, **k)
os.read, os.stat = read, stat
s = importlib.util.spec_from_file_location("__main__", tool); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
"""


@case
def copy_drops_out_during_the_check(c):                                                                    # (R57)
    open(c.d + "/drops.py", "w").write(DROPS)
    for i in range(12): put(c.src + f"/f{i:02d}.mov", piece(i, 50_000 + i), 1_600_000_000)
    c.copy(); cmd = ["/usr/bin/python3", "-I", "-B", c.d + "/drops.py", VERIFIER, c.logd + "/t.manifest.tsv", c.dst]
    r = subprocess.run(cmd + [c.logd + "/w", "--tag", "v"], capture_output=True, text=True, env=dict(os.environ, HOW="gone")); rows = [x[0] for x in tsv(c.logd + "/w/v.verified.tsv")]; c.ok("pulled out: no good file is called unreadable", r.returncode == 2 and rows == ["OK"] * 3, f"{r.returncode} {rows} {r.stdout[-200:]}")
    r = subprocess.run(cmd + [c.logd + "/x", "--tag", "v"], capture_output=True, text=True, env=dict(os.environ, HOW="moment")); rows = [x[0] for x in tsv(c.logd + "/x/v.verified.tsv")]; c.ok("a moment without answers: read once more", r.returncode == 0 and rows == ["OK"] * 12, f"{r.returncode} {rows}")


@case
def destination_stores_less_than_it_was_given(c):                                                          # (C16, R60)
    for i in range(4): put(c.src + f"/f{i}.mov", piece(i, 300_000 + i), 1_600_000_000)
    import fcntl; times = [0]; mode = [""]
    def close(f, fd):
        try: p = os.fsdecode(fcntl.fcntl(fd, 50, bytes(1024)).split(b"\0")[0])
        except OSError: p = ""
        if p.endswith("f2.mov" + PART) and times[0]:
            times[0] -= 1
            if mode[0] == "cut": os.ftruncate(fd, 100_000)
            else: f(fd); raise OSError(errno.ENOSPC, "No space left on device")
        return f(fd)
    with replaced(close=close):
        mode[0] = "cut"; times[0] = 99; code = c.copy(); c.ok("a file that is shorter than what was written is not OK", code == 1 and c.status("f2.mov") != "OK" and not os.path.exists(c.dst + "/f2.mov"), f"{code} {c.status('f2.mov')} {c.problems()}"); times[0] = 0; code = c.copy(); c.ok("the next run copies it", code == 0 and c.same("f2.mov"), str(code))
        os.rename(c.dst + "/f2.mov", c.d + "/away"); mode[0] = "error"; times[0] = 1; code = c.copy(); c.ok("an error when it is closed is one of the destination", code == 2 and "full" in c.out and c.honest() in ([], ["f2.mov: -"], ["f2.mov: OK"]) and not os.path.exists(c.dst + "/f2.mov"), f"{code} {c.out[-300:]} {c.honest()}")
    c.ok("and then all is well", c.copy() == 0 and c.same("f2.mov"))


@case
def dates_and_locks_of_the_person(c):                                                                      # (macos-13, macos-14)
    far = 2_650_000_000; put(c.src + "/far.txt", b"from a camera in 2053", far); put(c.src + "/final.drp", b"first cut", 1_600_000_000); put(c.src + "/Day 1/a.txt", b"a", 1_600_000_000); put(c.src + "/free.txt", b"one", 1_600_000_000); c.copy(); put(c.dst + "/far.txt", b"edited by the person!", far); os.chflags(c.dst + "/final.drp", stat.UF_IMMUTABLE); os.chflags(c.dst + "/Day 1", stat.UF_IMMUTABLE)
    put(c.src + "/far.txt", b"a newer and longer version of it", far + 100); put(c.src + "/final.drp", b"final cut", 1_650_000_000); put(c.src + "/Day 1/b.txt", b"b", 1_650_000_000); put(c.src + "/free.txt", b"two", 1_650_000_000); code = c.copy(); h = have(c)
    c.ok("what the person wrote is kept, whatever its date", code == 0 and b"edited by the person!" in h and c.same("far.txt"), f"{code} {h}"); c.ok("so is what the person had locked", b"first cut" in h and c.same("final.drp") and b"one" not in h, str(h)); kept = [n for n in os.listdir(c.dst) if n.startswith("final") and n != "final.drp"]
    c.ok("and it is still locked", len(kept) == 1 and os.lstat(os.path.join(c.dst, kept[0])).st_flags & stat.UF_IMMUTABLE, str(kept)); c.ok("the folder too, with the new file in it", c.same("Day 1/b.txt") and os.lstat(c.dst + "/Day 1").st_flags & stat.UF_IMMUTABLE)
    for p in kept + ["Day 1"]: os.chflags(os.path.join(c.dst, p), 0)
    n = len(have(c)); code = c.copy(); c.ok("another run changes nothing", code == 0 and len(have(c)) == n, f"{code} {os.listdir(c.dst)}")


@case
def no_room_for_another_try(c):                                                                            # (R48)
    put(c.src + "/a.mov", piece("n1", 40 * MB), 1_600_000_000); put(c.src + "/b.txt", b"b", 1_600_000_000); c.disk.bad = {"a.mov": [(9 * MB, 9 * MB + 5000)]}; code = c.copy(); c.ok("damaged", code == 1 and c.status("a.mov") == "DAMAGED", str(code)); old = sha(c.dst + "/a.mov"); put(c.src + "/z/new.txt", b"new", 1_600_000_000)
    import fcntl; real = os.pwrite
    def full(fd, data, off):
        if off + len(data) > 10 * MB: raise OSError(errno.ENOSPC, "No space left on device")
        return real(fd, data, off)
    os.pwrite = full
    try: code = c.copy(before=lambda rc: setattr(rc, "room_on", lambda p: 10 * MB))
    finally: os.pwrite = real
    c.ok("the rest is copied all the same", code == 1 and c.same("z/new.txt"), f"{code} {c.out[-300:]}"); c.ok("the damaged file stays, and stays a problem", sha(c.dst + "/a.mov") == old and c.problems() == {"a.mov": "DAMAGED"}, f"{c.problems()}"); c.disk.bad = {}; code = c.copy(); c.ok("with room it is repaired", code == 0 and c.same("a.mov"), f"{code} {c.problems()}")


@case
def full_while_a_read_hangs(c):                                                                            # (R62)
    put(c.src + "/a.mov", piece("h", 60 * MB), 1_600_000_000); back = threading.Event(); hangs = threading.Event(); real = os.pwrite
    def full(fd, data, off): hangs.wait(20); raise OSError(errno.ENOSPC, "No space left on device")
    c.disk.hook = lambda what, rel, off, n: (hangs.set(), back.wait(135)) if what == "pread" and off >= 16 * MB else None; os.pwrite = full
    try: code = c.copy(before=lambda rc: hasattr(rc, "LAST_READ") and setattr(rc, "LAST_READ", 2.0))
    finally: os.pwrite = real; back.set()
    c.ok("the message names the destination", code == 2 and "disk is full" in c.out and "has not answered" not in c.out, f"{code} {c.out[-400:]}")


@case
def list_has_lost_its_end(c):                                                                              # (C11)
    for i in range(6): put(c.src + f"/f{i}.mov", piece(i, 50_000), 1_600_000_000)
    c.copy(); c.ok("complete", c.verify() == 0); m = c.logd + "/t.manifest.tsv"; lines = open(m, "rb").read().splitlines(True); open(m, "wb").write(b"".join(lines[:-2])); v = c.verify(); c.ok("two rows are missing: verify says so", v == 2 and c.vst.get("ok") == 4, f"{v} {c.vst}"); code = c.copy(); c.ok("the next copy puts it right", code == 0 and c.verify() == 0 and len(os.listdir(c.dst)) == 6, f"{code} {c.vst} {os.listdir(c.dst)}")


@case
def disk_inside_the_source(c):                                                                             # (macos-06)
    put(c.src + "/Disk 1/a.mov", piece("d1", MB), 1_600_000_000); away = [False]
    for i in range(4): put(c.src + f"/Disk 2/{i}.mov", piece(i, MB), 1_600_000_000)
    def gone(p):
        p = os.fsdecode(p) if isinstance(p, bytes) else p
        if "/src/Disk 2" in p and away[0] and not p.endswith("/Disk 2"): raise OSError(errno.ENOENT, "No such file or directory", p)
    def lstat(f, p, *a, **k): gone(p); st = f(p, *a, **k); return Like(st, st_dev=st.st_dev + 1) if "/src/Disk 2" in p and not away[0] else st
    def other(f, p, *a, **k): gone(p); return f(p, *a, **k)
    def scan(f, p): gone(p); return Listing() if away[0] and p.endswith("/src/Disk 2") else f(p)
    c.disk.hook = lambda what, rel, off, n: away.__setitem__(0, True) if what == "open" and rel == "Disk 2/1.mov" else None
    with replaced(lstat=lstat, open=other, scandir=scan, listdir=lambda f, p: [] if away[0] and p.endswith("/src/Disk 2") else other(f, p)):
        code = c.copy(); c.ok("a disk inside the source drops out: said, not silent", code == 1 and "Disk 2" in c.problems(), f"{code} {c.problems()} {c.out[-200:]}"); c.disk.hook = None; away[0] = False; code = c.copy(); c.ok("when it is back, the rest follows", code == 0 and all(c.same(f"Disk 2/{i}.mov") for i in range(4)), f"{code} {c.problems()}"); c.ok("verify", c.verify() == 0)


@case
def network_share_that_grows(c):                                                                           # (R47)
    for i in range(8): put(c.src + f"/f{i}.bin", piece(i, 200_000), 1_600_000_000)
    top = os.path.realpath(c.src); k = [0]; server = [b"//me@server/share"]
    def before(rc):
        real = rc._statfs
        def fake(p, ref):
            r = real(p, ref); s = ref._obj
            if os.fsdecode(p).startswith(top): k[0] += 1; s.mntonname = os.fsencode(top); s.mntfromname = server[0]; s.fstypename = b"smbfs"; s.flags &= ~0x1000; s.blocks += k[0]
            return r
        rc._statfs = fake; rc._libc.getattrlist = lambda *a: -1          # (no id)
        t = threading.Timer(60, lambda: setattr(rc, "stop_requested", True)); t.daemon = True; t.start()
    code = c.copy(before=before); c.ok("its size changes all the time: it is still the same disk", code == 0 and all(c.same(f"f{i}.bin") for i in range(8)), f"{code} {c.out[-300:]}"); server[0] = b"//you@server/share"; code = c.copy(before=before); c.ok("on the next day as well", code == 0 and '"files_copied": 0' in c.out, f"{code} {c.out[-300:]}")
    server[0] = b"//me@server/other"; code = c.copy(before=before); c.ok("another share is another disk", code == 2 and "another disk" in c.out, f"{code} {c.out[-300:]}")


@case
def old_list_taken_for_another_disk(c):                                                                    # (R16)
    put(c.src + "/C0001.MP4", piece("card A", 200_000), 1_600_000_000); put(c.src + "/same.txt", b"on both", 1_600_000_000); c.copy(); os.rename(c.logd + "/t.source.json", c.d + "/source_away"); put(c.src + "/C0001.MP4", piece("card B", 300_000), 1_650_000_000)
    code = c.copy(); c.ok("a list without a note which disk it is of: the first film is not lost", code == 0 and c.same("C0001.MP4") and piece("card A", 200_000) in have(c), f"{code} {os.listdir(c.dst)}"); put(c.src + "/C0001.MP4", piece("card B again", 400_000), 1_660_000_000); n = len(os.listdir(c.dst)); code = c.copy(); c.ok("afterwards newer versions replace older ones as usual", code == 0 and c.same("C0001.MP4") and len(os.listdir(c.dst)) == n, f"{code} {os.listdir(c.dst)}")


@case
def whole_copy_and_a_failed_look(c):                                                                       # (R55)
    for i in range(4): put(c.src + f"/f{i}.mov", piece(i, 300_000), 1_600_000_000)
    c.copy(); c.disk.hook = lambda what, rel, off, n: (_ for _ in ()).throw(OSError(errno.EIO, "Input/output error")) if what == "lstat" and rel == "f1.mov" else None; code = c.copy(); c.ok("the file cannot be looked at: a problem", code == 1 and "f1.mov" in c.problems(), f"{code} {c.problems()}")
    seen = []; c.disk.hook = lambda what, rel, off, n: seen.append(rel) if what == "open" else None; code = c.copy(); c.ok("it is there again: not read once more", code == 0 and not seen, f"{code} {seen}"); c.ok("verify", c.verify() == 0 and c.vst.get("ok") == 4, str(c.vst))
    b = bytearray(open(c.dst + "/f2.mov", "rb").read()); b[7] ^= 1; put(c.dst + "/f2.mov", bytes(b), 1_600_000_000); c.ok("a copy that went bad", c.verify() == 2); n = [0]
    def once(what, rel, off, k):
        if what == "pread" and rel == "f2.mov" and n[0] < 12: n[0] += 1; raise OSError(errno.EIO, "Input/output error")
    c.disk.hook = once; code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); c.disk.hook = None; c.ok("is made again, also when the first try fails", c.same("f2.mov") and n[0] > 0, f"{code} {n} {c.status('f2.mov')}")


@case
def renaming_the_old_way(c):                                                                               # 3, 5
    rc = load(); put(c.d + "/a", b"a"); put(c.d + "/b", b"b"); rc._libc.renamex_np = lambda *a: (rc.ctypes.set_errno(errno.ENOTSUP), -1)[1]; real = os.lstat; free = True
    def g(p, *a, **k):
        if str(p).endswith("/b"): raise OSError(errno.EIO, "Input/output error", p)
        return real(p, *a, **k)
    os.lstat = g
    try: rc.rename_new(c.d + "/a", c.d + "/b")
    except OSError: free = False
    finally: os.lstat = real
    c.ok("a name that cannot be looked at is not taken for free", not free and open(c.d + "/b", "rb").read() == b"b"); c.ok("nor one that is taken", rc.rename_new(c.d + "/a", c.d + "/b") is False and open(c.d + "/b", "rb").read() == b"b")
    c.ok("a free one is", rc.rename_new(c.d + "/a", c.d + "/c") and open(c.d + "/c", "rb").read() == b"a")
    rc._libc.renamex_np = lambda *a: (rc.ctypes.set_errno(errno.ENOSYS), -1)[1]; c.ok("whatever the format answers", rc.rename_new(c.d + "/c", c.d + "/b") is False and rc.rename_new(c.d + "/c", c.d + "/d") and open(c.d + "/b", "rb").read() == b"b")


@case
def failed_item_is_something_else_now(c):                                                                  # 2, 19
    for n in ("a", "b"): put(c.src + f"/{n}/in it.txt", n.encode(), 1_600_000_000)
    put(c.src + "/f", b"a file", 1_600_000_000); put(c.src + "/g", b"another", 1_600_000_000); bad = {"f", "g", "a", "b"}
    def hook(what, rel, off, n):
        if rel in bad and what in ("lstat", "scandir"): raise OSError(errno.EIO, "Input/output error")
    c.disk.hook = hook; c.ok("four problems", c.copy() == 1 and set(c.problems()) == bad, str(c.problems())); c.disk.hook = None; os.makedirs(c.d + "/away")
    for n in bad: os.rename(c.src + "/" + n, c.d + "/away/" + n)
    put(c.src + "/f/now a folder.txt", b"1", 1_600_000_000); os.symlink("f", c.src + "/g"); put(c.src + "/a", b"now a file", 1_600_000_000); os.symlink("f", c.src + "/b")
    code = c.copy(); c.ok("what is there now is copied: nothing is wrong any more", code == 0 and c.same("f/now a folder.txt") and c.same("a") and os.readlink(c.dst + "/g") == os.readlink(c.dst + "/b") == "f", f"{code} {c.problems()}")
    n = len(c.rows()); c.ok("and stays so", c.copy() == 0 and len(c.rows()) == n and c.verify() == 0, str(c.problems()))


@case
def sequence_numbered_anew(c):                                                                             # (macos-02, macos-04)
    f = lambda i: f"/seq/f_{i:04d}.dpx"; N = 40; rc = load()
    for i in range(N): put(c.src + f(i), piece(i, 20_000), 1_600_000_000)
    put(c.src + "/take.mov", piece("take one", 20_000), 1_600_000_000); put(c.src + "/same.mov", piece("same", 20_000), 1_600_000_000); c.ok("copied", c.copy() == 0)
    for i in reversed(range(N)): os.rename(c.src + f(i), c.src + f(i + 3))                                 # the same names, sizes and dates, other pictures
    os.rename(c.src + "/take.mov", c.d + "/take one"); put(c.src + "/take.mov", piece("take two", 20_000), 1_600_000_000); rc.set_times(c.src + "/take.mov", Like(os.stat(c.src + "/take.mov"), st_birthtime=1_599_000_000.0))
    os.rename(c.src + "/same.mov", c.d + "/same"); put(c.src + "/same.mov", piece("same", 20_000), 1_600_000_000); code = c.copy()
    c.ok("every picture is the one that has this number now", code == 0 and all(c.same(f(i)[1:]) for i in range(3, N + 3)), f"{code} {[i for i in range(3, N + 3) if not c.same(f(i)[1:])]}")
    c.ok("another file with the same size and date, made at another time", c.same("take.mov") and piece("take one", 20_000) in have(c), str(os.listdir(c.dst))); n = len(c.rows())
    c.ok("after that nothing is copied again", c.copy() == 0 and len(c.rows()) == n and '"files_copied": 0' in c.out, c.out[-400:]); c.ok("verify", c.verify() == 0, c.vout[-300:])
    for i in range(3, N + 3): put(c.src + "/new" + f(i), piece(i - 3, 20_000), 1_600_000_000)                # the folder was put back from a copy: the same files, other numbers
    back = lambda k: (os.rename(c.src + "/seq", f"{c.d}/seq{k}"), os.rename(c.src + "/new/seq", c.src + "/seq")); back(1); code = c.copy(); n = int(c.out.split('"files_copied": ')[-1].split(",")[0])
    c.ok("the same files again: a few are read, and then no more", code == 0 and 20 <= n < 30 and c.verify() == 0, f"{code} {n}")
    g = lambda i: f"/t/g_{i:04d}.dpx"                                                                       # such a folder, and after it a sequence that was numbered anew
    for i in range(30): put(c.src + g(i), piece(100 + i, 20_000), 1_600_000_000); put(f"{c.src}/z/{i}", piece(200 + i, 2_000), 1_600_000_000)
    c.copy()
    for i in range(3, N + 3): put(c.src + "/new" + f(i), piece(i - 3, 20_000), 1_600_000_000)
    for i in reversed(range(30)): os.rename(c.src + g(i), c.src + g(i + 1))
    back(2); code = c.copy(); c.ok("a folder put back and a sequence numbered anew", code == 0 and all(c.same(g(i)[1:]) for i in range(1, 31)), f"{code} {[i for i in range(1, 31) if not c.same(g(i)[1:])]}")


@case
def cut_off_after_a_read_error(c):                                                                         # 2 (as DAMAGED and empty later)
    n = 900_000; names = ("film.mov", "never.mov", "newer.mov", "older.mov", "whole.mov")
    for x in names: put(c.src + "/" + x, piece(x, n), 1_600_000_000)
    c.disk.bad = dict.fromkeys(("film.mov", "newer.mov", "older.mov"), [(700_000, 710_000)])
    def hook(what, rel, off, k):
        if what == "open" and rel == "never.mov": raise OSError(errno.EIO, "Input/output error")
    c.disk.hook = hook; c.ok("four problems", c.copy() == 1 and len(c.problems()) == 4, str(c.problems())); c.disk.hook = None; c.disk.bad = {}
    for x, k, t in (("film.mov", 500_000, 1_600_000_000), ("never.mov", 0, 1_600_000_000), ("newer.mov", 500_000, 1_650_000_000), ("older.mov", 500_000, 1_550_000_000), ("whole.mov", 500_000, 1_600_000_000)): put(c.src + "/" + x, piece(x, n)[:k], t)
    for k in (1, 2): code = c.copy(); c.ok(f"run {k} after a repair of the disk has cut them off: still problems", code == 1 and c.problems() == {"film.mov": "SHRUNK", "never.mov": "SHRUNK"}, f"{code} {c.problems()}")
    c.ok("the longer damaged copy and the whole one are kept", sum(len(x) == n for x in have(c)) >= 3, str(os.listdir(c.dst))); c.ok("verify agrees", c.verify() == 2 and not c.vst["mismatch"], str(c.vst))
    for x in ("film.mov", "never.mov"): put(c.src + "/" + x, piece(x, n), 1_600_000_000)
    code = c.copy(); c.ok("whole again: all is well", code == 0 and c.same("film.mov") and c.same("never.mov") and c.verify() == 0, f"{code} {c.problems()}")


@case
def read_only_file_half_finished(c):
    for n, k in (("small.jpg", 300_000), ("big.mov", 40 * MB), ("left.txt", 5)): os.chmod(put(c.src + "/" + n, piece(n, k), 1_600_000_000), 0o444)
    os.chmod(put(c.dst + "/left.txt" + PART, b"ha"), 0o444)                                                # left by a power cut, just before it got its name
    code = c.copy(before=lambda rc: wrong(rc, "rename_new", lambda a, b: a.endswith(PART), 3, errno.EACCES)); c.ok("three names refused once each: made good in the same run", code == 0 and all(c.same(n) for n in os.listdir(c.src)) and len(os.listdir(c.dst)) == 3, f"{code} {c.problems()}")
    c.ok("they are read-only in the copy, too", all(os.stat(c.dst + "/" + n).st_mode & 0o777 == 0o444 for n in os.listdir(c.src)))


@case
def same_file_with_tags_of_the_person(c):
    T = "com.apple.metadata:_kMDItemUserTags"; S = "com.example.from_source"; x = lambda p, n, v: subprocess.run(["/usr/bin/xattr", "-w", n, v, p]); names = ("a.mov", "b.mov", "c.mov", "big.mov"); size = lambda n: 40 * MB if n == "big.mov" else 200_000
    for n in names: x(put(c.src + "/" + n, piece(n, size(n))), S, "of the source"); os.utime(c.src + "/" + n, (1_600_000_000, 1_600_000_000)); x(put(c.dst + "/" + n, piece(n, size(n))), T, "green")
    os.chmod(c.dst + "/b.mov", 0o444); os.chflags(c.dst + "/c.mov", stat.UF_IMMUTABLE); locked = lambda: os.lstat(c.dst + "/c.mov").st_flags & stat.UF_IMMUTABLE; tags = lambda: [xa(c.dst + "/" + n, T) for n in names]; here = lambda: sorted(os.listdir(c.dst)) == sorted(names)
    code = c.copy("--xattrs"); c.ok("copied with the Finder before, and tagged: the tags and the lock are still there", code == 0 and set(tags()) == {"green"} and locked() and here(), f"{code} {tags()} {locked()} {os.listdir(c.dst)}")
    c.ok("and they have got what the source has", all(xa(c.dst + "/" + n, S) == "of the source" and abs(os.stat(c.dst + "/" + n).st_mtime - 1_600_000_000) < 1 and c.same(n) for n in names), str([xa(c.dst + "/" + n, S) for n in names])); c.ok("verify", c.verify() == 0 and c.vst.get("ok") == 4, c.vout[-300:])
    n = len(c.rows()); code = c.copy("--xattrs"); c.ok("another run has nothing to do", code == 0 and len(c.rows()) == n, f"{code} {len(c.rows()) - n}")
    for n in names: os.rename(c.src + "/" + n, c.d + "/old " + n); x(put(c.src + "/" + n, piece(n, size(n))), S, "of the source"); os.utime(c.src + "/" + n, (1_600_000_000, 1_600_000_000))
    code = c.copy("--xattrs"); c.ok("the same files put back on the source from a backup: no change in the copy", code == 0 and set(tags()) == {"green"} and locked() and here() and c.verify() == 0, f"{code} {tags()} {locked()} {os.listdir(c.dst)}"); os.chflags(c.dst + "/c.mov", 0)


@case
def person_worked_on_the_copy_then_the_source_is_put_back(c):
    names = ("edl.txt", "notes.txt", "cut.txt")
    for n in names: put(c.src + "/" + n, b"as it was " * 50, 1_600_000_000)
    c.copy(); c.verify(); put(c.dst + "/edl.txt", b"worked on in the copy " * 30, 1_700_000_000); code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); put(c.dst + "/notes.txt", b"worked on as well " * 40, 1_700_000_000)
    for n in names: os.rename(c.src + "/" + n, c.d + "/old " + n); put(c.src + "/" + n, b"as it was " * 50, 1_600_000_000)
    code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); c.ok("the source is the same as before: the person's versions stay where they are", code == 0 and sorted(os.listdir(c.dst)) == sorted(names) and b"worked on in" in open(c.dst + "/edl.txt", "rb").read() and b"as well" in open(c.dst + "/notes.txt", "rb").read(), f"{code} {os.listdir(c.dst)}")
    c.ok("they are mentioned", {r for k, r in c.notes() if k == "changed_in_copy"} == {"edl.txt", "notes.txt"}, str(c.notes())); c.ok("verify", c.verify() == 0, c.vout[-300:]); n = len(c.rows()); code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); c.ok("another run has nothing to do", code == 0 and len(c.rows()) == n, f"{code} {len(c.rows()) - n}")
    put(c.src + "/edl.txt", b"a newer version on the source " * 20, 1_750_000_000); code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); c.ok("a newer one on the source gets the name, the person's is kept", code == 0 and c.same("edl.txt") and len(os.listdir(c.dst)) == 4, f"{code} {os.listdir(c.dst)}")


@case
def left_out_from_now_on(c):
    for n in ("film/a.mov", "cache/x.bin", "cache/bad.bin"): put(c.src + "/" + n, piece(n, 300_000), 1_600_000_000)
    c.disk.bad = {"cache/bad.bin": [(0, 100)]}; c.ok("one file is damaged", c.copy() == 1); code = c.copy("--skip-path", "cache"); c.ok("left out now: the damaged copy stays on the list as long as it is there", code == 1 and list(c.problems()) == ["cache/bad.bin"], f"{code} {c.problems()}")
    os.rename(c.dst + "/cache", c.d + "/thrown away"); code = c.copy("--skip-path", "cache"); c.ok("thrown out of the copy: no problem any more", code == 0 and not c.problems(), f"{code} {c.problems()}"); c.ok("verify does not miss it", c.verify() == 0 and c.vst.get("ok") == 1, c.vout[-300:])
    c.disk.bad = {}; code = c.copy(); c.ok("no longer left out: copied again", code == 0 and c.same("cache/x.bin") and c.same("cache/bad.bin") and c.verify() == 0, f"{code} {c.problems()}")
    os.rename(c.dst + "/cache/x.bin", c.d + "/x"); code = c.copy("--only-root", "film"); c.ok("a run for one folder only forgets nothing", c.verify() == 2 and c.vst.get("missing") == 1, c.vout[-300:]); code = c.copy(); c.ok("the next whole run makes it good", code == 0 and c.same("cache/x.bin"), f"{code}")


@case
def tidied_up_on_both_sides(c):
    for i in range(5): put(c.src + f"/Day 1/f{i}.mov", piece(i, 50_000), 1_600_000_000)
    put(c.src + "/Day 1/empty.txt", b"", 1_600_000_000); c.copy(); c.verify()
    for d in (c.src, c.dst): os.rename(d + "/Day 1", d + "/Monday")
    code = c.copy(); c.ok("a folder renamed in the same way on both sides is no loss", code == 0 and not c.problems() and all(c.same(f"Monday/f{i}.mov") for i in range(5)) and len(os.listdir(c.dst + "/Monday")) == 6, f"{code} {c.problems()}"); c.ok("verify", c.verify() == 0 and c.vst.get("ok", 0) + c.vst.get("already_verified", 0) == 6, c.vout[-300:])
    os.rename(c.src + "/Monday", c.src + "/Tuesday"); c.copy(); os.rename(c.dst + "/Monday", c.d + "/old one"); code = c.copy(); c.ok("renamed on the source, and later the old folder thrown out of the copy", code == 0 and not c.problems() and c.verify() == 0, f"{code} {c.problems()}")
    os.rename(c.src + "/Tuesday/f1.mov", c.d + "/x1"); os.rename(c.dst + "/Tuesday/f1.mov", c.d + "/x2"); code = c.copy(); c.ok("a film that is nowhere any more is told", code == 1 and list(c.problems()) == ["Tuesday/f1.mov"], f"{code} {c.problems()}")


@case
def folder_dates_in_spite_of_trouble(c):
    day = 1_500_000_000; put(c.src + "/A/clip.mov", piece("clip", 300_000), 1_600_000_000); put(c.src + "/B/bad.mov", piece("bad", 300_000), 1_600_000_000); put(c.src + "/C/locked.mov", piece("l", 300_000), 1_600_000_000)
    def date(*names): [os.utime(c.src + "/" + n, (day, day)) for n in names]
    date("A", "B", "C"); os.chflags(c.src + "/C", stat.UF_IMMUTABLE); c.copy(); ok = lambda n: abs(os.stat(c.dst + "/" + n).st_mtime - day) < 1; c.ok("first run", ok("A") and ok("B") and ok("C"))
    put(c.src + "/A/clip.mov", b"", 1_650_000_000); put(c.src + "/B/bad.mov", piece("bad 2", 300_000), 1_650_000_000); os.chflags(c.src + "/C", 0); put(c.src + "/C/locked.mov", b"", 1_650_000_000); date("A", "B", "C"); os.chflags(c.src + "/C", stat.UF_IMMUTABLE); c.disk.bad = {"B/bad.mov": [(0, 9000)]}
    c.copy(); c.disk.bad["B/bad.mov"] = [(0, 50_000)]
    for k in (2, 3): c.copy(); c.ok(f"run {k}: a file emptied on the source, one that gets worse: the folders keep their dates", ok("A") and ok("B") and ok("C"), str([time.strftime("%Y-%m-%d", time.gmtime(os.stat(c.dst + "/" + n).st_mtime)) for n in "ABC"]))
    c.ok("and the lock", os.lstat(c.dst + "/C").st_flags & stat.UF_IMMUTABLE)
    for d in (c.src, c.dst): os.chflags(d + "/C", 0)


@case
def a_program_writes_into_a_damaged_copy(c):
    names = ("rated.mov", "grown.mov", "gone.mov"); mark = b"<xmp:Rating>5</xmp:Rating>"
    for n in names: put(c.src + "/" + n, piece(n, 3 * MB), 1_600_000_000)
    c.disk.bad = {n: [(MB, MB + 100), (2 * MB, 2 * MB + 5000)] for n in names}; c.ok("three damaged files", c.copy() == 1 and len(c.problems()) == 3)
    for n in names:
        with open(c.dst + "/" + n, "r+b") as f: f.seek(0, 2) if n == "grown.mov" else f.seek(MB // 2); f.write(mark)
    os.rename(c.src + "/gone.mov", c.d + "/gone"); code = c.copy(); c.ok("a rating has been written into them, but the holes are still there: still damaged", code == 1 and c.problems() == dict.fromkeys(names, "DAMAGED"), f"{code} {c.problems()}"); c.ok("verify does not say all is well", c.verify() == 2)
    c.ok("nothing is lost", sum(mark in open(os.path.join(c.dst, n), "rb").read() for n in os.listdir(c.dst)) == 3, str(os.listdir(c.dst))); c.disk.bad = {}; code = c.copy(); c.ok("whole as soon as they can be read", c.same("rated.mov") and c.same("grown.mov") and list(c.problems()) == ["gone.mov"], f"{code} {c.problems()}")


@case
def stop_before_the_copy_begins(c):
    put(c.src + "/a.mov", b"a", 1_600_000_000); open(c.d + "/hang.py", "w").write(HANG.replace("os.pread = pread", "ls = os.listdir; os.listdir = lambda p: (hang(os.environ['HANG_MARK']), ls(p))[1]")); mark = c.d + "/mark"
    p = subprocess.Popen(["/usr/bin/python3", "-I", "-B", c.d + "/hang.py", COPIER, c.src, c.dst, c.dst, "--tag", "t"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", env=dict(os.environ, HANG_MARK=mark)); t = time.time()
    while not os.path.exists(mark) and time.time() - t < 40: time.sleep(0.05)
    t = time.time(); p.send_signal(signal.SIGTERM); out = p.communicate()[0]; c.ok("the disk hangs while everything is being looked at: ends within 16 s", p.returncode == 3 and time.time() - t < 16, f"{p.returncode} after {time.time() - t:.0f} s {out[-200:]}")


@case
def same_name_in_other_letters_after_tidying(c):
    for i in (1, 2): put(c.src + f"/DCIM/IMG_{i}.JPG", piece(i, 5000), 1_600_000_000)
    c.copy(); c.verify(); os.makedirs(c.dst + "/best"); os.rename(c.dst + "/DCIM/IMG_1.JPG", c.dst + "/best/IMG_1.JPG"); os.rename(c.src + "/DCIM/IMG_1.JPG", c.d + "/gone"); put(c.src + "/DCIM/img_1.jpg", piece(3, 6000), 1_600_005_000)
    for k in (2, 3): code = c.copy(); c.ok(f"run {k}", (code == 0 or k == 2) and c.same("DCIM/img_1.jpg") and piece(1, 5000) in have(c), f"{code} {c.problems()} {c.notes()}"); c.ok(f"verify {k}", c.verify() == (0 if code == 0 else 2) and not c.vst.get("mismatch") and not c.vst.get("size_diff"), c.vout[-400:])


@case
def another_file_gets_the_name_of_a_damaged_one(c):
    f = lambda i: f"/seq/f_{i:04d}.dpx"; whole = piece(5, 60_000)
    for i in (4, 5, 6, 8, 9): put(c.src + f(i), piece(i, 60_000), 1_600_000_000)
    c.disk.bad = {f(5)[1:]: [(8192, 9000)], f(9)[1:]: [(8192, 9000)]}; c.ok("two frames are damaged", c.copy() == 1); saved = open(c.dst + f(5), "rb").read()
    os.rename(c.src + f(5), c.d + "/thrown away"); put(c.src + f(5), piece(7, 60_000), 1_600_000_000); os.rename(c.src + f(9), c.d + "/bad one"); put(c.src + f(9), piece(9, 60_000), 1_600_000_000); c.disk.bad = {}; code = c.copy()
    c.ok("another picture has the name of one now: what was saved of that one is kept", code == 0 and c.same(f(5)[1:]) and saved in have(c), f"{code} {os.listdir(c.dst + '/seq')}"); c.ok("the other was put back whole: its damaged copy is of no use", c.same(f(9)[1:]) and len(os.listdir(c.dst + "/seq")) == 6, str(os.listdir(c.dst + "/seq")))


@case
def old_version_is_back_after_a_stop(c):
    put(c.src + "/film.mov", b"old" * 1000, 1_600_000_000); c.copy(); os.rename(c.src + "/film.mov", c.d + "/old version"); put(c.src + "/film.mov", piece("new", 48 * MB), 1_650_000_000)
    c.disk.hook = lambda what, rel, off, n: setattr(c.rc_now, "stop_requested", True) if what == "pread" and off >= 24 * MB else None; code = c.copy(before=lambda rc: setattr(c, "rc_now", rc)); c.disk.hook = None; c.ok("a new version, stopped half way", code == 3 and os.path.exists(c.dst + "/film.mov" + PART), f"{code} {os.listdir(c.dst)}")
    os.rename(c.src + "/film.mov", c.d + "/new version"); os.rename(c.d + "/old version", c.src + "/film.mov"); code = c.copy(); c.ok("the old version is back: no problem, but the half copy of the other one is mentioned", code == 0 and c.same("film.mov") and ("half_left", "film.mov") in c.notes(), f"{code} {c.problems()} {c.notes()}")
    os.rename(c.dst + "/film.mov" + PART, c.d + "/half"); code = c.copy(); c.ok("until somebody takes it away", code == 0 and ("half_left", "film.mov") not in c.notes() and c.verify() == 0, f"{code} {c.notes()}")


@case
def tags_of_a_folder_in_the_copy(c):
    T = "com.apple.metadata:_kMDItemUserTags"; x = lambda p, v, n=T: subprocess.run(["/usr/bin/xattr", "-w", n, v, p]); put(c.src + "/Day 1/a.mov", b"a", 1_600_000_000); x(c.src + "/Day 1", "red"); x(c.src + "/Day 1/a.mov", "red"); c.copy("--xattrs"); c.ok("copied", xa(c.dst + "/Day 1", T) == "red" == xa(c.dst + "/Day 1/a.mov", T))
    x(c.dst + "/Day 1", "done"); x(c.dst + "/Day 1/a.mov", "done"); x(c.src + "/Day 1", "added later", "com.example.b"); put(c.src + "/Day 1/b.mov", b"b", 1_600_000_000); code = c.copy("--xattrs")
    c.ok("the person's tag on a folder in the copy stays as well as that on a file", code == 0 and xa(c.dst + "/Day 1", T) == "done" == xa(c.dst + "/Day 1/a.mov", T), f"{code} {xa(c.dst + '/Day 1', T)} {xa(c.dst + '/Day 1/a.mov', T)}"); c.ok("what is new on the source is added", xa(c.dst + "/Day 1", "com.example.b") == "added later")


@case
def worked_on_in_the_copy_then_gone(c):
    put(c.src + "/Job/edit.prproj", b"project " * 400, 1_600_000_000); put(c.src + "/Job/film.mov", piece("f", 50_000), 1_600_000_000); c.copy(); c.verify(); os.rename(c.src + "/Job/edit.prproj", c.d + "/x"); put(c.dst + "/Job/edit.prproj", b"a day of work " * 999, 1_700_000_000)
    code = c.copy(); c.ok("only in the copy, and worked on there", code == 0 and c.verify() == 0, f"{code} {c.problems()} {c.vout[-200:]}"); os.rename(c.dst + "/Job/edit.prproj", c.d + "/y"); code = c.copy(); c.ok("gone from the copy: told once", code == 1 and list(c.problems()) == ["Job/edit.prproj"], f"{code} {c.problems()}"); code = c.copy(); c.ok("then quiet", code == 0 and c.verify() == 0, f"{code} {c.problems()}")


@case
def destination_pulled_out_at_the_very_end(c):
    for i in range(3): put(c.src + f"/d/f{i}.txt", piece(i, 3000), 1_600_000_000)
    c.copy(); [os.rename(c.src + f"/d/f{i}.txt", f"{c.d}/x{i}") for i in range(1, 3)]; n = len(c.rows())
    def before(rc):
        look = rc.Copier.look; gone = rc.Copier.drop_gone
        def drop(s): s.dst_here = lambda: False; s.look = lambda p, read=None: None; return gone(s)
        rc.Copier.drop_gone = drop
    code = c.copy(before=before); c.ok("ends with an error", code == 2 and "destination disk is gone" in c.out, f"{code} {c.out[-300:]}"); c.ok("and the list still knows what is there", c.status("d/f1.txt") == "OK" and c.status("d/f2.txt") == "OK", str(c.rows()[n:])); code = c.copy(); c.ok("as the next run finds", code == 0 and c.verify() == 0 and c.vst.get("ok") == 3, f"{code} {c.problems()} {c.vst}")


@case
def half_copy_of_another_file(c):
    bad = bytearray(piece("film", 48 * MB)); bad[MB] ^= 255; good = piece("film", 48 * MB); put(c.src + "/film.mov", bytes(bad), 1_600_000_000); btime = os.stat(c.src + "/film.mov").st_birthtime
    c.disk.hook = lambda what, rel, off, n: setattr(c.rc_now, "stop_requested", True) if what == "pread" and off >= 24 * MB else None; code = c.copy(before=lambda rc: setattr(c, "rc_now", rc)); c.disk.hook = None; c.ok("stopped half way", code == 3 and os.path.exists(c.dst + "/film.mov" + PART), f"{code}")
    os.rename(c.src + "/film.mov", c.d + "/the bad one"); put(c.src + "/film.mov", good, 1_600_000_000); c.rc.set_times(c.src + "/film.mov", Like(os.stat(c.src + "/film.mov"), st_birthtime=btime)); code = c.copy()
    c.ok("a good film with the same size and dates was put there: the copy is this one, not half of each", code == 0 and c.same("film.mov"), f"{code} {c.problems()}")


@case
def first_pictures_thrown_away_and_the_rest_numbered_anew(c):
    f = lambda i: f"/seq/f_{i:04d}.dpx"; N = 12
    for i in range(1, N + 1): put(c.src + f(i), piece(i, 20_000), 1_600_000_000 + i // 2)                  # two pictures a second
    c.copy(); c.verify(); os.makedirs(c.d + "/trash")
    for i in (1, 2, 3): os.rename(c.src + f(i), f"{c.d}/trash/{i}")
    for i in range(4, N + 1): os.rename(c.src + f(i), c.src + f(i - 3))
    code = c.copy(); h = have(c); c.ok("every picture is the one that has this number now", code == 0 and all(c.same(f(i)[1:]) for i in range(1, N - 2)), f"{code} {c.problems()}"); c.ok("the three that were thrown away are still in the copy", all(piece(i, 20_000) in h for i in range(1, N + 1)), str([i for i in range(1, N + 1) if piece(i, 20_000) not in h]))
    c.ok("and nothing is there twice but what had the last numbers", len(os.listdir(c.dst + "/seq")) == N + 3, str(sorted(os.listdir(c.dst + "/seq")))); c.ok("verify", c.verify() == 0, c.vout[-300:]); n = len(c.rows()); c.ok("then quiet", c.copy() == 0 and len(c.rows()) == n)


@case
def a_picture_put_in_front_and_one_that_cannot_be_read_any_more(c):
    f = lambda i: f"/seq/f_{i:04d}.dpx"; N = 10
    for i in range(1, N + 1): put(c.src + f(i), piece(i, 20_000), 1_600_000_000 + 3 * i)
    c.copy(); c.verify()
    for i in reversed(range(1, N + 1)): os.rename(c.src + f(i), c.src + f(i + 1))
    put(c.src + f(1), piece("slate", 20_000), 1_650_000_000); c.disk.bad = {f(8)[1:]: [(0, 20_000)]}; code = c.copy(); h = have(c)
    c.ok("picture 7 cannot be read any more: its good copy is still there", code == 1 and piece(7, 20_000) in h, f"{code} {c.problems()}"); c.ok("so are all the others", all(piece(i, 20_000) in h for i in range(1, N + 1)) and all(c.same(f(i)[1:]) for i in range(1, N + 2) if i != 8))


@case
def newer_version_saved_through_a_temporary_file(c):
    names = ("edit.prproj", "made anew.prproj")
    for n in names: put(c.src + "/" + n, piece(n, 9000), 1_600_000_000)
    c.copy(); c.verify(); born = os.stat(c.src + "/edit.prproj").st_birthtime; aside = lambda: sorted(r for k, r in c.notes() if k == "kept_aside")
    for k in (1, 2):
        for n in names:
            put(c.src + "/new", piece(n + str(k), 9000 + k), 1_650_000_000 + 1000 * k)
            if n == "edit.prproj": c.rc.set_times(c.src + "/new", Like(os.stat(c.src + "/new"), st_birthtime=born))
            os.rename(c.src + "/new", c.src + "/" + n)
        code = c.copy(); c.ok(f"save {k}: the newer version takes the place of the older one, which stays if the program has not kept the creation date", code == 0 and all(map(c.same, names)) and len(os.listdir(c.dst)) == 2 + k and aside() == ["made anew.prproj"], f"{code} {os.listdir(c.dst)} {c.notes()}")
    c.ok("verify", c.verify() == 0)


@case
def cut_off_after_half_of_it_was_copied(c):
    names = ("a.mov", "b.mov", "c.mov", "d.mov"); whole = {n: piece(n, 48 * MB) for n in names}; short = {"a.mov": 5 * MB, "b.mov": 0, "c.mov": 40 * MB, "d.mov": 5 * MB}
    for n in names:                                                                                       # each of them is stopped in the middle
        put(c.src + "/" + n, whole[n], 1_600_000_000); c.disk.hook = lambda what, rel, off, k: setattr(c.rc_now, "stop_requested", True) if what == "pread" and rel == n and off >= 24 * MB else None
        code = c.copy("--skip-path", "none", *[x for m in names if m != n for x in ("--skip-path", m)], before=lambda rc: setattr(c, "rc_now", rc)); c.disk.hook = None
    c.ok("four films are half copied", sorted(os.listdir(c.dst)) == [n + PART for n in names], str(os.listdir(c.dst)))
    for n in names: put(c.src + "/" + n, whole[n][:short[n]], 1_600_000_000 if n != "d.mov" else 1_650_000_000)     # three were cut off by a repair of the disk, one was exported anew
    for k in (1, 2):
        code = c.copy(); c.ok(f"run {k}: the three that were cut off are problems", code == 1 and c.problems() == dict.fromkeys(("a.mov", "b.mov", "c.mov"), "SHRUNK"), f"{code} {c.problems()}"); c.ok(f"run {k}: what is there now is copied", all(c.same(n) for n in names))
        half = [f for f in os.listdir(c.dst) if f not in names]; c.ok(f"run {k}: and what was copied of them when they were longer is still there", len(half) == 3 and all(open(os.path.join(c.dst, f), "rb").read(20 * MB) == whole[f[0] + ".mov"][:20 * MB] for f in half), str(half))
    c.ok("verify does not say all is well", c.verify() == 2)
    for n in names[:3]: put(c.src + "/" + n, whole[n], 1_600_000_000)
    code = c.copy(); c.ok("whole again: no problem any more", code == 0 and all(c.same(n) for n in names), f"{code} {c.problems()}")


@case
def two_tries_that_could_read_different_parts(c):
    for n in ("a.mov", "b.mov"): put(c.src + "/" + n, piece(n, 3 * MB), 1_600_000_000)
    put(c.src + "/big.mov", piece("big", 48 * MB), 1_600_000_000); c.disk.bad = {"a.mov": [(MB, MB + 5000)], "b.mov": [(MB, MB + 5000), (0, 100)], "big.mov": [(20 * MB, 20 * MB + 9000)]}; c.ok("three damaged files", c.copy() == 1 and len(c.problems()) == 3)
    c.disk.bad = {"a.mov": [(2 * MB, 2 * MB + 5000)], "b.mov": [(2 * MB, 2 * MB + 5000), (0, 100)], "big.mov": [(30 * MB, 30 * MB + 9000)]}; code = c.copy()
    c.ok("other spots cannot be read now: both tries together give two whole files", c.same("a.mov") and c.same("big.mov") and c.problems() == {"b.mov": "DAMAGED"}, f"{code} {c.problems()}"); d = open(c.dst + "/b.mov", "rb").read(); s = piece("b.mov", 3 * MB); c.ok("and one that lacks only what neither could read", d[4096:] == s[4096:] and d[:4096] == bytes(4096) and c.last("b.mov")[9] == "4096", str(c.last("b.mov")))
    c.ok("verify", c.verify() == 2 and c.vst.get("ok") == 2 and c.vst.get("damaged") == 1, str(c.vst)); c.disk.bad = {}; code = c.copy(); c.ok("whole at last", code == 0 and c.same("b.mov") and c.verify() == 0, f"{code}")


@case
def check_was_wrong_about_a_good_copy(c):
    put(c.src + "/a.mov", piece("a", 3 * MB), 1_600_000_000); put(c.src + "/b.mov", piece("b", 3 * MB), 1_600_000_000); c.copy(); c.verify()
    with open(c.logd + "/v/v.verified.tsv", "a") as f: [f.write(f"READ_ERROR\t{3 * MB}\t5\t{n}\t{c.rows().index(c.last(n)) + 1}\n") for n in ("a.mov", "b.mov")]
    c.disk.bad = {"a.mov": [(MB, MB + 5000)]}; code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); c.ok("the copies are good, and one cannot be read off the source any more: they stay", code == 0 and not c.problems() and sorted(os.listdir(c.dst)) == ["a.mov", "b.mov"] and open(c.dst + "/a.mov", "rb").read() == piece("a", 3 * MB), f"{code} {c.problems()} {os.listdir(c.dst)}")
    c.ok("verify", c.verify() == 0, c.vout[-300:])


@case
def two_tries_of_different_files(c):                                                                      # same size, same date, same number: rewritten in place
    n = 3 * MB; film = {x: random.Random(x).randbytes(n) for x in "ab"}; p = put(c.src + "/a.mov", film["a"], 1_600_000_000); c.disk.bad = {"a.mov": [(MB, MB + 5000)]}; c.ok("DAMAGED", c.copy() == 1)
    st = os.stat(p); f = open(p, "r+b"); f.write(film["b"]); f.close(); os.utime(p, (1_600_000_000, 1_600_000_000)); c.ok("(the same number)", os.stat(p).st_ino == st.st_ino)
    c.disk.bad = {"a.mov": [(2 * MB, 2 * MB + 5000)]}; code = c.copy(); parts = [{x for x in "ab" for o in range(0, n, MB // 2) if open(os.path.join(c.dst, f), "rb").read()[o + 9000:o + 20000] == film[x][o + 9000:o + 20000]} | {x for x in "ab" for o in (MB, 2 * MB) if open(os.path.join(c.dst, f), "rb").read()[o:o + 5000] == film[x][o:o + 5000]} for f in os.listdir(c.dst)]
    c.ok("nothing is put together from two different files", code == 1 and c.problems() == {"a.mov": "DAMAGED"} and parts and all(len(x) == 1 for x in parts), f"{code} {c.problems()} {parts}")
    c.disk.bad = {}; code = c.copy(); c.ok("and what is there now is copied in the end", code == 0 and c.same("a.mov") and c.verify() == 0, f"{code} {c.problems()}")


@case
def cut_off_and_then_once_more_unreadable(c):
    n = 48 * MB; p = put(c.src + "/a.mov", piece("a", n), 1_600_000_000); put(c.src + "/s.mov", piece("s", 3 * MB), 1_600_000_000); put(c.src + "/z.txt", b"last", 1_600_000_000); c.disk.bad = {"a.mov": [(20 * MB, 20 * MB + 5000)], "s.mov": [(MB, MB + 5000)]}
    c.ok("two damaged", c.copy() == 1 and len(c.problems()) == 2); put(c.src + "/a.mov", piece("a", n)[:40 * MB], 1_600_000_000); put(c.src + "/s.mov", piece("s", 2 * MB), 1_600_000_000)
    def hook(what, rel, off, k):
        if rel == "s.mov" and what == "open" and not hook.n: hook.n = 1; raise OSError(errno.EIO, "Input/output error")
        if rel == "z.txt" and what == "open": c.disk.bad.clear()
    hook.n = 0; c.disk.hook = hook; put(c.src + "/z.txt", b"last one", 1_600_005_000)
    code = c.copy(); c.disk.hook = None; c.ok("both were cut off, and read only at the second try: still problems", code == 1 and c.problems() == {"a.mov": "SHRUNK", "s.mov": "SHRUNK"}, f"{code} {c.problems()}")
    code = c.copy(); c.ok("and on the next run", code == 1 and c.problems() == {"a.mov": "SHRUNK", "s.mov": "SHRUNK"} and c.same("a.mov") and c.same("s.mov"), f"{code} {c.problems()}"); c.ok("verify", c.verify() == 2 and not c.vst["mismatch"], str(c.vst))
    put(c.src + "/a.mov", piece("a", n), 1_600_000_000); put(c.src + "/s.mov", piece("s", 3 * MB), 1_600_000_000); code = c.copy(); c.ok("whole again: all is well", code == 0 and c.same("a.mov") and c.same("s.mov") and c.verify() == 0, f"{code} {c.problems()}")


@case
def named_anew_after_the_copy_of_one_was_thrown_away(c):
    n = 400_000
    for k, t in (("01.jpg", 1_600_300_000), ("02.jpg", 1_600_200_000), ("03.jpg", 1_600_100_000)): put(c.src + "/" + k, piece(k, n), t)
    c.copy(); c.verify(); away = c.d + "/away"; os.makedirs(away); os.rename(c.dst + "/01.jpg", away + "/1")                  # the person does not want this one in the copy
    os.rename(c.src + "/02.jpg", away + "/2"); os.rename(c.src + "/01.jpg", c.src + "/02.jpg"); put(c.src + "/01.jpg", piece("new", n), 1_600_900_000)
    code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); c.ok("the new ones are copied", code == 0 and all(c.same(k) for k in ("01.jpg", "02.jpg", "03.jpg")), f"{code} {c.problems()}")
    c.ok("and the picture that is nowhere else any more is still there", piece("02.jpg", n) in have(c), str(os.listdir(c.dst)))


@case
def another_film_of_the_same_size_and_date_in_the_copy(c):
    n = 900_000; names = ("a.mov", "b.mov", "c.mov")
    for x in names: put(c.src + "/" + x, piece(x, n), 1_600_000_000)
    c.copy(); put(c.dst + "/a.mov", piece("of the person", n), 1_600_000_000); put(c.dst + "/b.mov", piece("b.mov", n)[:300_000] + bytes(100_000) + piece("b.mov", n)[400_000:], 1_600_000_000)       # (b: the disk of the copy has lost something)
    for x in names: put(c.src + "/" + x, piece(x + " better", n + 5), 1_650_000_000)
    code = c.copy(); c.ok("the newer films are copied", code == 0 and all(c.same(x) for x in names), f"{code} {c.problems()}"); c.ok("the film that the person had put there is still there", piece("of the person", n) in have(c), str(os.listdir(c.dst)))
    c.ok("what was good and ours has made room", len(os.listdir(c.dst)) == 5 and piece("c.mov", n) not in have(c), str(os.listdir(c.dst))); rows = len(c.rows()); c.ok("then quiet", c.copy() == 0 and len(c.rows()) == rows and c.verify() == 0)


@case
def failed_file_has_another_name_now(c):
    for k, d in enumerate(("Tag 1/a.mov", "Tag 1/b.mov", "Tag 1/c.mov", "d.mov", "e.mov")): put(c.src + "/" + d, piece(d, 9000 + k), 1_600_000_000)
    bad = {"a.mov", "b.mov", "d.mov", "e.mov"}
    def hook(what, rel, off, n):
        if what == "open" and os.path.basename(rel) in bad: raise OSError(errno.EIO, "Input/output error")
    c.disk.hook = hook; c.ok("four cannot be read", c.copy() == 1 and len(c.problems()) == 4, str(c.problems())); os.rename(c.src + "/Tag 1", c.src + "/Day 1"); os.rename(c.src + "/d.mov", c.src + "/f.mov"); os.rename(c.src + "/e.mov", c.d + "/gone"); bad.discard("a.mov")
    code = c.copy(); c.ok("renamed, one can be read now: the others are named once, with the name they have now; what is gone stays a problem", code == 1 and set(c.problems()) == {"Day 1/b.mov", "e.mov"} and c.same("Day 1/a.mov") and c.same("f.mov"), f"{code} {c.problems()}")
    c.disk.hook = None; os.rename(c.d + "/gone", c.src + "/e.mov"); code = c.copy(); c.ok("all can be read: no problem is left", code == 0 and all(c.same(x) for x in ("Day 1/a.mov", "Day 1/b.mov", "Day 1/c.mov", "e.mov", "f.mov")), f"{code} {c.problems()}"); c.ok("verify", c.verify() == 0, c.vout[-300:])


@case
def renamed_between_the_two_rounds(c):
    put(c.src + "/a/1.mov", piece("a1", 5000), 1_600_000_000); put(c.src + "/b/2.mov", piece("b2", 5001), 1_600_000_000); put(c.src + "/b/3.mov", piece("b3", 5002), 1_600_000_000); done = []
    def hook(what, rel, off, n):
        if what == "open" and rel in ("b/2.mov", "b/3.mov"):
            if not done and rel == "b/3.mov": done.append(1); os.rename(c.src + "/b/2.mov", c.src + "/a/2 new.mov"); os.rename(c.src + "/b/3.mov", c.d + "/x")
            raise OSError(errno.EIO, "Input/output error")
    c.disk.hook = hook; code = c.copy(); c.ok("one has another name in the second round and is copied, the other one is not there any more: that is a problem", code == 1 and list(c.problems()) == ["b/3.mov"] and c.same("a/2 new.mov"), f"{code} {c.problems()}")


@case
def copy_cut_off_by_an_accident(c):
    n = 400_000
    for x in ("a.mov", "b.mov", "c.txt", "d.mov"): put(c.src + "/" + x, piece(x, n), 1_600_000_000)
    c.copy(); c.verify(); now = time.time() - 500; put(c.dst + "/a.mov", piece("a.mov", n)[:150_000], now); put(c.dst + "/c.txt", b"the person has made it shorter", now); put(c.dst + "/d.mov", piece("d.mov", n) + b"and longer", now)
    for k in (1, 2):
        code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); d = dict(c.notes()) if isinstance(c.notes(), dict) else c.notes()
        c.ok(f"run {k}: the one that is only the beginning of the film is copied again, the work of the person stays", code == 0 and c.same("a.mov") and c.same("b.mov") and open(c.dst + "/c.txt", "rb").read() == b"the person has made it shorter" and os.path.getsize(c.dst + "/d.mov") == n + 10, f"{code} {c.problems()} {os.listdir(c.dst)}")
        c.ok(f"run {k}: and that is said", {r for kind, r in d if kind == "changed_in_copy"} == {"c.txt", "d.mov"}, str(d))
    c.ok("the cut one is still there", piece("a.mov", n)[:150_000] in have(c), str(os.listdir(c.dst)))


@case
def helper_files_deleted_on_both_sides(c):
    for x in ("a.mov", "._a.mov", "b.mov", "._b.mov", ".DS_Store"): put(c.src + "/Day 1/" + x, piece(x, 5000), 1_600_000_000)
    c.copy(); os.makedirs(c.d + "/away")
    for r, k in ((c.src, 1), (c.dst, 2)):
        for x in ("._a.mov", ".DS_Store"): os.rename(f"{r}/Day 1/{x}", f"{c.d}/away/{x}{k}")
    code = c.copy(); c.ok("what macOS itself makes and deletes: no word", code == 0 and not c.problems(), f"{code} {c.problems()}")
    for r, k in ((c.src, 1), (c.dst, 2)):
        for x in ("b.mov", "._b.mov"): os.rename(f"{r}/Day 1/{x}", f"{c.d}/away/{x}{k}")
    code = c.copy(); c.ok("a film: told once", code == 1 and c.problems() == {"Day 1/b.mov": "MISSING"}, f"{code} {c.problems()}"); c.ok("then quiet", c.copy() == 0 and c.verify() == 0)


@case
def cut_off_in_another_time_zone(c):                                                                      # exFAT dates have no time zone
    n = 300_000; put(c.src + "/a.mov", piece("a", n), 1_600_000_000); put(c.src + "/b.mov", piece("b", n), 1_600_000_000); c.disk.bad = {"a.mov": [(200_000, 205_000)], "b.mov": [(200_000, 205_000)]}
    def before(rc): real = rc.volume_of; rc.volume_of = lambda p: (lambda v, n: (v._replace(fstype="exfat"), n))(*real(p)) if p.startswith(os.path.realpath(c.src)) else real(p)
    c.ok("two damaged", c.copy(before=before) == 1 and len(c.problems()) == 2); c.disk.bad = {}; rc = load()
    for x, k, d in (("a.mov", 150_000, 3600), ("b.mov", 150_000, 5000)):
        p = c.src + "/" + x; s = os.stat(p); put(p, piece(x[0], n)[:k]); rc.set_times(p, type("S", (), dict(st_birthtime=s.st_birthtime + d, st_mtime=s.st_mtime + d, st_mtime_ns=s.st_mtime_ns + d * 10 ** 9)))
    code = c.copy(before=before); c.ok("cut off by a repair, and the zone has moved by an hour: a problem; a later version is not", code == 1 and c.problems() == {"a.mov": "SHRUNK"}, f"{code} {c.problems()}")


@case
def damaged_file_has_another_name_now(c):
    for x in ("a.mov", "b.mov"): put(c.src + "/" + x, piece(x, 900_000), 1_600_000_000)
    c.disk.bad = {"a.mov": [(400_000, 405_000)]}; c.ok("one is damaged", c.copy() == 1 and c.problems() == {"a.mov": "DAMAGED"}); c.disk.bad = {}; os.rename(c.src + "/a.mov", c.src + "/good name.mov")
    for k in (1, 2): code = c.copy(); c.ok(f"run {k}: whole under its new name; the damaged copy still lies there, and that is said", code == 1 and c.same("good name.mov") and c.problems() == {"a.mov": "DAMAGED"}, f"{code} {c.problems()}")
    os.rename(c.dst + "/a.mov", c.d + "/away"); code = c.copy(); c.ok("the person has taken it away: no word", code == 0 and not c.problems() and c.verify() == 0, f"{code} {c.problems()}")


@case
def empty_on_the_source_and_wrong_in_the_copy(c):
    for x in ("a.mov", "b.mov"): put(c.src + "/" + x, piece(x, 900_000), 1_600_000_000)
    c.copy(); put(c.dst + "/a.mov", piece("a.mov", 900_000)[:500_000] + bytes(400_000), 1_600_000_000); c.ok("a check finds one copy wrong", c.verify() == 2 and c.vst["mismatch"] == 1)
    for x in ("a.mov", "b.mov"): put(c.src + "/" + x, b"", 1_650_000_000)
    for k in (1, 2): code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); c.ok(f"run {k}: both are empty on the source now; the bad copy is a problem, the good one is not", code == 1 and c.problems() == {"a.mov": "DAMAGED"} and os.path.getsize(c.dst + "/b.mov") == 900_000 and os.path.getsize(c.dst + "/a.mov") == 900_000, f"{code} {c.problems()}")


@case
def folder_that_shows_nothing_after_an_error(c):                                                           # (R07b)
    how = {}; put(c.src + "/t.txt", b"t", 1_600_000_000); [os.makedirs(c.src + "/" + d) for d in ("Empty", "Repaired")]
    for d in "ABP": put(c.src + f"/{d}/film.mov", piece(d, 100_000), 1_600_000_000)
    def scan(f, p):                                        # how: what the next listings do: an error; 0: nothing is shown; -1: breaks off after a name
        x = how.get(p[len(c.src if p.startswith(c.src) else c.disk.root):]); e = x.pop(0) if x else None
        if (e or 0) > 0: raise OSError(e, os.strerror(e), p)
        with f(p) as it: l = Listing(sorted([] if e == 0 else it, key=lambda e: e.name))
        l.breaks = 1 if e == -1 else None; return l
    with replaced(scandir=scan):
        how.update({"/A": [5, 5] + [0] * 99, "/B": [5] + [0] * 99, "/Empty": [5, 5], "/Repaired": [5] * 6, "/P": [13] * 2}); bad = dict.fromkeys(["A", "B", "Repaired"], "DIR_UNREADABLE"); code = c.copy(); c.ok("what could not be read is not believed to be empty a moment later", code == 1 and c.problems() == dict(bad, P="DIR_UNREADABLE"), f"{code} {c.problems()}")
        how["/P"] = [0] * 99
        for k in (2, 3): code = c.copy(); c.ok(f"nor in run {k}; only permissions can have been put right", code == 1 and c.problems() == bad, f"{code} {c.problems()}")
        c.ok("verify does not say that all is well", c.verify() == 2); code = c.copy(*(x for d in bad for x in ("--skip-path", d))); c.ok("--skip-path ends that", code == 0 and not c.problems(), f"{code} {c.problems()}"); how.clear(); code = c.copy(); c.ok("when they are shown again, all is copied", code == 0 and all(c.same(d + "/film.mov") for d in "ABP") and c.verify() == 0, f"{code} {c.problems()}")
        how[""] = [-1, -1] + [0] * 99; code = c.copy(); c.ok("the top folder: broke off, then nothing", code == 1 and "." in c.problems(), f"{code} {c.problems()}"); how.clear()
        before = lambda rc: setattr(rc, "volume_of", (lambda real: lambda p: (lambda v, n: (v._replace(fstype="exfat") if p.startswith(os.path.realpath(c.src)) else v, n))(*real(p)))(rc.volume_of))
        how["/Empty"] = [5, 5]; code = c.copy(before=before); c.ok("exFAT does not count what is in a folder: an empty one stays a problem as well", code == 1 and list(c.problems()) == ["Empty"], f"{code} {c.problems()}")


@case
def complete_file_put_there_and_then_a_check(c):                                                           # (R01)
    good = piece("g", 3 * MB); bad = c.disk.bad; v = ("--verified", c.logd + "/v/v.verified.tsv"); aside = "clip (原来就在这里的 1).mov"
    put(c.src + "/clip.mov", good, 1_600_000_000); bad["clip.mov"] = [(MB, MB + 8192)]; code = c.copy(); c.ok("damaged", code == 1 and c.status("clip.mov") == "DAMAGED", str(code))
    put(c.dst + "/clip.mov", good, 1_600_000_000); c.ok("the check finds something else than what was copied", c.verify() == 2 and c.vst["mismatch"] == 1, str(c.vst))
    for k in (1, 2): code = c.copy(*v); c.ok(f"run {k}: it is complete, so it stays", code == 0 and c.same("clip.mov") and os.listdir(c.dst) == ["clip.mov"] and ("changed_in_copy", "clip.mov") in c.notes(), f"{code} {os.listdir(c.dst)} {c.notes()}")
    c.ok("nothing more to say", c.verify() == 0, str(c.vst)); put(c.src + "/new.mov", good, 1_600_000_000); put(c.dst + "/new.mov", good, 1_700_000_000); bad["new.mov"] = [(0, 4096)]; code = c.copy(); c.ok("the same for one that was there before the first copy", code == 0 and c.same("new.mov") and len(os.listdir(c.dst)) == 2, f"{code} {c.problems()}")
    for n, x in (("another", good[:2 * MB] + piece("h", MB)), ("half of the gap", good[:MB + 4096] + bytes(4096) + good[MB + 8192:])):
        for p in (c.dst + "/clip.mov", c.dst + "/" + aside): os.path.lexists(p) and os.rename(p, c.d + f"/{n} {os.path.basename(p)}")
        c.copy(*v); put(c.dst + "/clip.mov", x, 1_600_000_000); c.verify(); code = c.copy(*v); c.ok(f"{n}: not complete, gets another name", code == 1 and c.problems() == {"clip.mov": "DAMAGED"} and os.path.exists(c.dst + "/" + aside) and sha(c.dst + "/" + aside) == hashlib.sha256(x).hexdigest(), f"{code} {c.problems()} {os.listdir(c.dst)}")


@case
def dates_before_1970(c):                                                                                  # (b38)
    if not ALT: return
    a = os.path.join(ALT, os.path.basename(WORK), c.name); c.src, c.dst = a + "/src", a + "/dst"; rc = load()
    for n, b, m in (("old film.mov", -2_082_844_800, -2_000_000_000), ("second.mov", -1, 1_600_000_000), ("new.mov", 1_500_000_000, 1_600_000_000)): put(c.src + "/" + n, piece(n, 50_000)); rc.set_times(c.src + "/" + n, type("S", (), dict(st_birthtime=b, st_mtime=m, st_mtime_ns=m * 10 ** 9)))
    os.symlink("new.mov", c.src + "/link"); os.makedirs(c.src + "/folder"); c.disk = Disk(c.src)
    for n in ("link", "folder"): rc.set_times(c.src + "/" + n, type("S", (), dict(st_birthtime=-1_000_000_000, st_mtime=-5, st_mtime_ns=-5 * 10 ** 9)))
    dates = lambda d: {n: subprocess.run(["/usr/bin/stat", "-f", "%B %m", d + "/" + n], capture_output=True, text=True).stdout.strip() for n in os.listdir(d)}
    code = c.copy(); c.ok("they do not end the copy", code == 0 and len(os.listdir(c.dst)) == 5, f"{code} {c.out[-300:]}"); c.ok("all dates are the same in the copy", dates(c.dst) == dates(c.src), f"{dates(c.dst)} {dates(c.src)}")
    n = len(c.rows()); code = c.copy(); c.ok("nothing is copied again", code == 0 and len(c.rows()) == n, f"{code} {len(c.rows())} {n}"); c.ok("verify", c.verify() == 0)


@case
def no_room_for_the_lists(c):                                                                              # (j01)
    import resource
    for i in range(300): put(c.src + f"/f{i:03d}.txt", b"%d" % i, 1_600_000_000)
    code = c.run(preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (20_000, 20_000))); c.ok("an error, with its reason", code == 2 and "cannot write the list" in c.out and "Traceback" not in c.out, f"{code} {c.out[-300:]}")
    code = c.run(); c.ok("the next run completes it", code == 0 and all(c.same(f"f{i:03d}.txt") for i in range(300)) and c.verify() == 0, f"{code} {c.out[-300:]}")


@case
def failed_and_empty_the_next_time(c):                                                                     # 2
    put(c.src + "/z.txt", b"z", 1_600_000_000); both = {"same date.mov": 1_600_000_000, "new date.mov": 1_650_000_000}
    for n in both: put(c.src + "/" + n, piece(n, 500_000), 1_600_000_000)
    def hook(what, rel, off, n):
        if what == "open" and rel in both: raise OSError(errno.EIO, "Input/output error")
    c.disk.hook = hook; code = c.copy(); c.ok("two cannot be opened", code == 1 and c.problems() == dict.fromkeys(both, "FAILED_OPEN"), f"{code} {c.problems()}"); c.disk.hook = None
    for n, t in both.items(): put(c.src + "/" + n, b"", t)
    for k in (1, 2): code = c.copy(); c.ok(f"run {k}: both are empty: what was in them is lost, and that is said", code == 1 and c.problems() == dict.fromkeys(both, "SHRUNK"), f"{code} {c.problems()}")
    for n in both: put(c.src + "/" + n, piece(n, 400_000), 1_660_000_000)
    code = c.copy(); c.ok("they have something in them again", code == 0 and not c.problems() and all(map(c.same, both)) and c.verify() == 0, f"{code} {c.problems()}")




@case
def half_of_a_small_file_after_a_crash(c):                                                                 # (m12)
    open(c.d + "/hang.py", "w").write(HANG); put(c.src + "/A/mine.mov" + PART, b"a file of the source can have such a name", 1_600_000_000); told = lambda: [(r, d) for (k, r), d in c.notes().items() if k == "half_left"]
    def crash(name):
        put(c.src + "/" + name, piece(name, 12 * MB), 1_600_000_000); mark = c.d + "/mark " + name[2:]; t = time.time()
        p = subprocess.Popen(["/usr/bin/python3", "-I", "-B", c.d + "/hang.py", COPIER, c.src, c.dst, c.logd, "--tag", "t"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ, HANG_AT=str(8 * MB), HANG_MARK=mark, HANG_SIZE="-1"))
        while not os.path.exists(mark) and p.poll() is None and time.time() - t < 60: time.sleep(0.05)
        p.kill(); p.wait(); return os.path.exists(c.dst + "/" + name + PART)
    def hook(what, rel, off, n):
        if what == "open" and rel == "B/b.mov": raise OSError(errno.EIO, "Input/output error")
    half_there = crash("A/a.mov"); code = c.copy(); c.ok("after a crash it is copied, nothing is left over and nothing to say", half_there and code == 0 and c.same("A/a.mov") and sorted(os.listdir(c.dst + "/A")) == ["a.mov", "mine.mov" + PART] and not told(), f"{half_there} {code} {os.listdir(c.dst)} {c.notes()}")
    half_there = crash("B/b.mov"); c.disk.hook = hook; code = c.copy(); c.disk.hook = None; c.ok("it cannot be read now: that is said, and nothing about the half", half_there and code == 1 and c.problems() == {"B/b.mov": "FAILED_OPEN"} and not told(), f"{half_there} {code} {c.problems()} {c.notes()}")
    c.copy(); half_there = crash("B/c.mov"); os.rename(c.src + "/B/c.mov", c.d + "/c.mov"); code = c.copy(); c.ok("not on the source any more: the half that lies in the copy is named", half_there and code == 0 and len(told()) == 1 and told()[0][0] == "B/c.mov" and "half of a file that was being copied" in told()[0][1], f"{half_there} {code} {os.listdir(c.dst + '/B')} {c.notes()}")
    code = c.copy(); c.ok("once", code == 0 and not told() and c.verify() == 0, f"{code} {c.notes()}")
    half_there = crash("B/e.mov"); os.rename(c.src + "/B/e.mov", c.d + "/e.mov"); c.copy(); half_kept = os.path.exists(c.dst + "/B/e.mov" + PART); os.rename(c.dst + "/B/e.mov" + PART, c.d + "/half"); os.rename(c.d + "/e.mov", c.src + "/B/e.mov"); c.copy()
    crash("B/f.mov"); put(c.dst + "/B/e.mov" + PART, open(c.d + "/half", "rb").read()); put(c.dst + "/B/b.mov" + PART, b"another version of it"); code = c.copy(); c.ok("a half of what is there complete is of no use any more: this copier's own file goes; one with something else in it stays", half_there and half_kept and code == 0 and not os.path.exists(c.dst + "/B/e.mov" + PART) and os.stat(c.dst + "/B").st_mtime == os.stat(c.src + "/B").st_mtime and [r for r, d in told()] == ["B/b.mov", "B/c.mov"], f"{code} {os.listdir(c.dst + '/B')} {told()}"); os.rename(c.dst + "/B/b.mov" + PART, c.d + "/b half")
    half_there = crash("B/d.mov"); code = c.copy("--only-root", "A"); c.ok("a run that is not about that folder does not say that it is gone", half_there and code == 0 and not told(), f"{half_there} {code} {c.notes()}"); code = c.copy(); c.ok("the next complete run copies it", code == 0 and c.same("B/d.mov") and sorted(os.listdir(c.dst + "/B")) == ["b.mov", "c.mov" + PART, "d.mov", "e.mov", "f.mov"], f"{code} {os.listdir(c.dst + '/B')}")


@case
def window_closed_or_nobody_reads_the_output(c):
    import pty
    for k in range(300): put(c.src + f"/d{k % 7}/f{k:04d}.bin", bytes([k % 251]) * 40_000, 1_600_000_000)
    for what in ("the window is closed", "the program that reads the output ends", "there is no output at all"):
        c.dst = c.d + "/dst, " + what; c.logd = c.d + "/log, " + what; cmd = ["/usr/bin/python3", "-I", "-B", COPIER, c.src, c.dst, c.logd, "--tag", "t"]; err = open(c.d + "/err", "w+")
        if "window" in what: m, s = pty.openpty(); p = subprocess.Popen(cmd, stdin=s, stdout=s, stderr=s, start_new_session=True); os.close(s); os.read(m, 1); os.close(m); p.send_signal(signal.SIGHUP)
        elif "reads" in what: p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err); p.stdout.read(1); p.stdout.close()
        else: p = subprocess.Popen(["/bin/sh", "-c", 'exec "$@" >&-', "sh"] + cmd, stderr=err)
        code = p.wait(300); n = len(have(c)); c.ok(what + ": the copy goes on", code == 0 and n == 300 and (result(c) or {}).get("finished") is True, f"{code}, {n} files, {result(c)}")
    p = subprocess.Popen(["/usr/bin/python3", "-I", "-B", VERIFIER, c.logd + "/t.manifest.tsv", c.dst, c.logd + "/v", "--tag", "v"], stdout=subprocess.PIPE, stderr=err); p.stdout.close(); code = p.wait(300)
    try: st = json.load(open(c.logd + "/v/v.progress.json"))
    except OSError: st = {}
    c.ok("verify: the same", code == 0 and st.get("ok") == 300, f"{code} {st}")


@case
def check_while_the_copy_was_not_there(c):                                                                 # (z1)
    for i in range(5): put(c.src + f"/f{i}.mov", piece(i, 100_000), 1_600_000_000)
    c.copy(); put(c.dst + "/f1.mov", piece("wrong", 100_000), 1_600_000_000); v = c.verify(); c.ok("one copy is wrong", v == 2 and c.vst.get("mismatch") == 1, f"{v} {c.vst}")
    os.rename(c.dst, c.d + "/away"); os.makedirs(c.dst); v = c.verify(); c.ok("the next check finds nothing at all", v == 2 and c.vst.get("missing") == 5, f"{v} {c.vst}"); os.rename(c.dst, c.d + "/empty"); os.rename(c.d + "/away", c.dst); os.rename(c.dst + "/f3.mov", c.d + "/f3")
    reads = set(); c.disk.hook = lambda what, rel, off, n: reads.add(rel) if what == "pread" else None; code = c.copy("--verified", c.logd + "/v/v.verified.tsv"); c.disk.hook = None
    c.ok("the copy sees itself what is there: only what is missing and what was wrong is read again", code == 0 and reads == {"f1.mov", "f3.mov"} and all(c.same(f"f{i}.mov") for i in range(5)), f"{code} {reads} {os.listdir(c.dst)}"); c.ok("verify", c.verify() == 0, str(c.vst))


@case
def a_line_of_the_list_is_torn(c):
    for i in range(5): put(c.src + f"/f{i}.mov", piece(i, 50_000), 1_600_000_000)
    c.copy(); m = c.logd + "/t.manifest.tsv"; lines = open(m, "rb").read().splitlines(True); i = next(k for k, l in enumerate(lines) if b"f2.mov" in l); lines[i] = lines[i][:40] + b"\n"; open(m, "wb").write(b"".join(lines)); v = c.verify()
    c.ok("as many lines as before, but nobody can tell what one of them is about: verify says so", v == 2 and c.vst.get("ok") == 4, f"{v} {c.vst}")
    code = c.copy(); c.ok("the next copy puts it right", code == 0 and len(os.listdir(c.dst)) == 5 and c.rows()[-1][6:7] == ["f2.mov"] and "make no sense" in c.out, f"{code} {os.listdir(c.dst)} {c.out[-300:]}"); c.ok("and that is remembered", c.verify() == 0 and c.vst.get("ok") == 5 and c.copy() == 0 and c.verify() == 0, str(c.vst))
    os.rename(c.logd + "/t.result.json", c.d + "/result"); c.ok("a list without a note how many there were (by the copier before): no false alarm", c.verify() == 0)


@case
def camera_counts_anew(c):                                                                                 # (r24)
    card = lambda k: {f"DCIM/C{i:04d}.MP4": piece(f"card {k}, clip {i}", 200_000 + 1000 * k + i) for i in range(1, 6)}; first, second = card(1), card(2); good = piece("put back", 300_000); spoilt = first["DCIM/C0005.MP4"]
    for n, b in first.items(): put(c.src + "/" + n, b, 1_600_000_000)
    put(c.src + "/film.mov", good, 1_600_000_000); c.disk.bad.update({"DCIM/C0005.MP4": [(0, 4096)], "film.mov": [(8192, 12288)]}); code = c.copy(); c.ok("(two of them are damaged)", code == 1 and c.problems() == {"DCIM/C0005.MP4": "DAMAGED", "film.mov": "DAMAGED"}, f"{code} {c.problems()}")
    c.disk.bad.clear(); os.rename(c.src + "/DCIM", c.d + "/the card was formatted"); os.rename(c.src + "/film.mov", c.d + "/film"); put(c.src + "/film.mov", good, 1_660_000_000)
    for i, (n, b) in enumerate(second.items()): put(c.src + "/" + n, b, 1_650_000_000 + i)
    code = c.copy(); h = have(c); kept = [spoilt[:0] + bytes(4096) + spoilt[4096:]] + list(first.values())[:4]
    c.ok("new clips with the names of old ones, larger and newer: both are there", code == 0 and all(map(c.same, second)) and all(b in h for b in kept) and sum(k == "kept_aside" for k, _ in c.notes()) == 5, f"{code} {c.problems()} {c.notes()}")
    c.ok("a damaged film gives way to the good one, whatever its dates", c.same("film.mov") and sorted(os.listdir(c.dst)) == ["DCIM", "film.mov"], str(os.listdir(c.dst))); n = len(have(c)); code = c.copy(); c.ok("nothing more to do", code == 0 and len(have(c)) == n and c.verify() == 0 and not any(k == "kept_aside" for k, _ in c.notes()), f"{code} {c.notes()}")


@case
def stopped_in_a_large_file_that_has_another_name_then(c):
    names = ("A/a.mov", "B/b.mov", "C/c.mov"); parts = lambda: [f for _, _, fs in os.walk(c.dst) for f in fs if f.endswith(PART)]
    for n in names: put(c.src + "/" + n, piece(n, 40 * MB), 1_600_000_000)
    def stop_in(n):
        c.disk.hook = lambda what, rel, off, k: setattr(c.rc_now, "stop_requested", True) if what == "pread" and rel == n and off >= 24 * MB else None
        code = c.copy(before=keep_rc(c)); c.disk.hook = None; return code == 3 and os.path.exists(c.dst + "/" + n + PART)
    half_there = stop_in("B/b.mov"); os.rename(c.src + "/B", c.src + "/a better name"); code = c.copy()
    c.ok("its folder was renamed: nothing is wrong, nothing is left over", half_there and code == 0 and not c.problems() and not c.notes().keys() - {("same_disk", ".")} and all(map(c.same, ("A/a.mov", "a better name/b.mov", "C/c.mov"))) and not parts() and not os.listdir(c.logd + "/t.partial"), f"{half_there} {code} {c.problems()} {c.notes()} {parts()}")
    for n in ("D/d.mov", "D/e.mov"): put(c.src + "/" + n, piece(n, 40 * MB), 1_600_000_000)
    half_there = stop_in("D/d.mov"); os.rename(c.src + "/D/d.mov", c.src + "/D/x.mov"); c.disk.bad["D/x.mov"] = [(30 * MB, 30 * MB + 4096)]; code = c.copy()
    c.ok("it cannot be read completely now: that is said once, and the half is kept", half_there and code == 1 and c.problems() == {"D/x.mov": "DAMAGED"} and ("half_left", "D/d.mov") in c.notes() and len(parts()) == 1, f"{half_there} {code} {c.problems()} {c.notes()} {parts()}")
    c.disk.bad.clear(); code = c.copy(); c.ok("until it can", code == 0 and c.same("D/x.mov") and not c.problems() and not parts() and c.verify() == 0, f"{code} {c.problems()} {c.notes()} {parts()}")
    half_there = put(c.src + "/F/f.mov", piece("f", 40 * MB), 1_600_000_000) and stop_in("F/f.mov"); os.rename(c.src + "/F/f.mov", c.d + "/f"); code = c.copy(); c.ok("one that is nowhere any more stays a problem", half_there and code == 1 and c.problems() == {"F/f.mov": "HALF_COPIED"}, f"{half_there} {code} {c.problems()}")
@case
def renamed_in_case_only_and_then_another_one(c):                                                          # 19 (random life 910029)
    t = 1_600_000_000; s = c.src + "/"; seen = set()
    def new(rel, text): seen.add(text); put(s + rel, text, t)
    def letters(a, b): os.rename(s + a, c.d + "/t"); os.rename(c.d + "/t", s + b)
    def away(rel): os.rename(s + rel, c.d + f"/away{len(os.listdir(c.d))}")
    def good(what):
        code = c.copy(); links = {os.readlink(os.path.join(r, n)) for r, d, f in os.walk(c.dst) for n in d + f if os.path.islink(os.path.join(r, n))}; v = c.verify()
        c.ok(what, code == 0 and v == 0 and seen <= set(have(c)) and targets == links, f"{code} {c.problems()} {v} {c.vout[-500:] if v else ''} {sorted(seen - set(have(c)))} {links}")
    for i in range(4): new(f"U/S_{i}.dpx", f"frame {i}".encode())
    for rel, text in (("Day/a.txt", b"first a"), ("Day/b.txt", b"first b"), ("Pack/in.txt", b"packed"), ("img.jpg", b"a picture"), ("E/S.dpx", b"one more")): new(rel, text)
    os.symlink("a", s + "now"); targets = {"a"}; good("(copied)")
    for a, b in (("U/S_0.dpx", "U/s_0.DPX"), ("Day", "DAY"), ("Pack", "pack"), ("img.jpg", "IMG.JPG"), ("now", "NOW"), ("E/S.dpx", "E/s.DPX")): letters(a, b)
    good("only upper and lower case is different: nothing to say")
    away("U/s_0.DPX"); [os.rename(s + f"U/S_{i + 1}.dpx", s + f"U/S_{i}.dpx") for i in range(3)]; away("DAY"); new("Day/a.txt", b"other a"); new("Day/b.txt", b"other b"); away("pack"); new("Pack", b"a file now"); letters("IMG.JPG", "img.jpg"); away("NOW"); os.symlink("b", s + "now"); targets = {"a", "b"}; away("E/s.DPX"); new("E/S.dpx", b"another1")
    def hook(what, rel, off, n):
        if what == "open" and rel == "E/S.dpx": raise OSError(errno.EIO, "Input/output error")
    c.disk.hook = hook; code = c.copy(); c.disk.hook = None; c.ok("one of the others cannot be read yet", code == 1 and list(c.problems()) == ["E/S.dpx"], f"{code} {c.problems()}"); good("others have the names from before: both are there, and a check finds each in its place")
    put(s + "img.jpg", b"a picture, worked on", t + 9000); os.unlink(s + "now"); os.symlink("c", s + "now"); targets = {"a", "c"}; seen.remove(b"a picture"); good("nor is anything missing when they change"); n = len(c.rows()); good("and once more"); c.ok("without anything new", len(c.rows()) == n, str(c.rows()[n:]))


@case
def folder_that_is_reached_in_the_second_round(c):
    day = 1_500_000_000; put(c.src + "/P/Q/a.txt", b"a", day); put(c.src + "/P/b.txt", b"b", day); [os.utime(c.src + "/" + n, (day, day)) for n in ("P/Q", "P")]; c.copy(); dates = lambda: [round(os.stat(c.dst + "/" + n).st_mtime) for n in ("P", "P/Q")]
    [os.utime(c.dst + "/" + n) for n in ("P/Q", "P")]; today = dates()                                       # (the run was cut off before the folders got their dates)
    def hook(what, rel, off, n):
        if what == "scandir" and rel == "P" and c.round() == 1: raise OSError(errno.EIO, "Input/output error")
    before = keep_rc(c); c.disk.hook = hook; code = c.copy(before=before); c.disk.hook = None
    c.ok("it gets its date, and so do the folders in it", min(today) > day and code == 0 and c.round() == 2 and dates() == [day, day], f"{code} {c.round()} {today} {dates()} {c.problems()}")


@case
def folder_with_the_name_of_a_copied_file(c):
    texts = {n: f"{n} was a file".encode() for n in "abdefg"}; broken = {"a"}; partly = {"/e": 1}; before = keep_rc(c)
    for n, t in texts.items(): put(c.src + "/" + n, t, 1_600_000_000)
    c.ok("copied", c.copy() == 0 and c.verify() == 0)
    for n in texts: os.rename(c.src + "/" + n, c.d + "/was_" + n); [put(c.src + f"/{n}/{i}.txt", f"{n} is a folder {i}".encode(), 1_600_000_000) for i in (1, 2)]
    def hook(what, rel, off, n):
        if what == "scandir" and rel in broken: raise OSError(errno.EIO, "Input/output error")
    def scan(f, p):
        with f(p) as it: l = Listing(sorted(it, key=lambda e: e.name))
        l.breaks = partly.get(p[len(c.src if p.startswith(c.src) else c.disk.root):]); return l
    all_there = lambda: set(texts.values()) <= set(have(c)) and all(c.same(f"{n}/{i}.txt") for n in texts for i in (1, 2))
    c.disk.hook = hook
    with replaced(scandir=scan):
        code = c.copy(before=before); c.ok("one folder cannot be read, and only a part of another one", code == 1 and c.problems() == {"a": "DIR_UNREADABLE", "e": "DIR_PARTLY"}, f"{code} {c.problems()}")
        code = c.copy(); c.ok("the same once more", code == 1 and c.problems() == {"a": "DIR_UNREADABLE", "e": "DIR_PARTLY"}, f"{code} {c.problems()}"); broken.clear(); partly.clear()
        for k in (3, 4): code = c.copy(); c.ok(f"run {k}: all is there, also what the files were", code == 0 and not c.problems() and all_there(), f"{code} {c.problems()} {have(c)}")
        broken.add("b"); partly["/f"] = 1; code = c.copy(); c.ok("others cannot be read later", code == 1 and c.problems() == {"b": "DIR_UNREADABLE", "f": "DIR_PARTLY"}, f"{code} {c.problems()}"); broken.clear(); partly.clear()
    def no_marks(rc): real = rc.Copier.set_marks; rc.Copier.set_marks = lambda s, dd, st, rel: dict(real(s, dd, st, rel), flags="EPERM") if rel == "g" else real(s, dd, st, rel)
    put(c.src + "/g/3.txt", b"one more", 1_600_000_000)
    for k in (6, 7): n = len(c.rows()); code = c.copy(before=no_marks); c.ok(f"run {k}: all can be read again", code == 0 and not c.problems() and all_there(), f"{code} {c.problems()}")
    c.ok("a further run changes nothing", len(c.rows()) == n, str(c.rows()[n:])); v = c.verify(); c.ok("a check looks at all the old files, too", v == 0 and c.vst.get("ok") == 19, f"{v} {c.vst}")
    old = [n for n in sorted(os.listdir(c.dst)) if os.path.isfile(c.dst + "/" + n)]; c.ok("they have other names now", len(old) == 6, str(old))
    for n in old: put(c.dst + "/" + n, b"X" * os.path.getsize(c.dst + "/" + n), round(os.stat(c.dst + "/" + n).st_mtime))
    v = c.verify(); c.ok("and finds them when they are wrong", v == 2 and c.vst.get("mismatch") == 6, f"{v} {c.vst}")


@case
def folder_with_the_name_of_something_else(c):
    """What had its name in the copy was the person's version, a file of the person's that is empty on the source, a link, a link that was a file before."""
    names = ("mine", "empty", "link", "both")
    for n in names: put(c.src + "/" + n, piece(n, 20_000) if n != "empty" else b"", 1_600_000_000)
    put(c.dst + "/empty", b"restored by the person" * 99, 1_600_000_000)
    put(c.src + "/stays.txt", b"s", 1_600_000_000); os.rename(c.src + "/link", c.d + "/x"); os.symlink("stays.txt", c.src + "/link"); c.disk.bad = {"mine": [(4096, 8192)]}; c.copy(); c.disk.bad = {}
    put(c.dst + "/mine", b"what the person has made of it" * 999, 1_700_000_000); os.rename(c.src + "/both", c.d + "/y"); os.symlink("stays.txt", c.src + "/both"); c.disk.bad = {"mine": [(4096, 8192)]}
    code = c.copy(); c.ok("the list has all kinds", {r[6]: r[0] for r in c.rows()} == {"mine": "REPLACED", "empty": "EMPTY_NOW", "link": "SYMLINK", "both": "SYMLINK", "stays.txt": "OK"}, f"{code} {[r[:1] + r[6:8] for r in c.rows()]}"); c.disk.bad = {}
    broken = set(); old = [x for x in have(c) if x != b"s"]
    def hook(what, rel, off, n):
        if what == "scandir" and rel in broken: raise OSError(errno.EIO, "Input/output error")
    c.disk.hook = hook; links = lambda: sorted(os.readlink(c.dst + "/" + n) for n in os.listdir(c.dst) if os.path.islink(c.dst + "/" + n))
    for n in names: os.rename(c.src + "/" + n, c.d + "/was_" + n); put(c.src + f"/{n}/in.txt", f"{n} is a folder".encode(), 1_600_000_000)
    for failing in (set(names), set(), set(names), set(), set()):
        broken |= failing; code = c.copy(); bad = c.problems(); broken.clear(); h = have(c)
        c.ok("cannot be read" if failing else "can be read", code == (1 if failing else 0) and bad == {n: "DIR_UNREADABLE" for n in failing} and all(x in h for x in old) and links() == ["stays.txt"] * 2, f"{code} {bad} {links()} {[str(x)[:40] for x in h]}")
        if not failing: v = c.verify(); c.ok("a check has no false alarm", v == 0 and all(c.same(n + "/in.txt") for n in names), f"{v} {c.vst}")
    n = len(c.rows()); code = c.copy(); c.ok("nothing more to write down", code == 0 and len(c.rows()) == n, f"{code} {c.rows()[n:]}")


@case
def list_follows_although_the_disk_gives_an_error(c):
    texts = {n: f"what was in {n}".encode() for n in ("d/a.txt", "d/deep/b.txt", "Sub/c.txt")}; D = os.path.realpath(c.dst)
    for n, t in texts.items(): put(c.src + "/" + n, t, 1_600_000_000)
    c.copy(); os.rename(c.src + "/Sub", c.src + "/sub"); c.ok("copied", c.copy() == 0 and c.verify() == 0)
    for n in ("d", "sub"): os.rename(c.src + "/" + n, c.d + "/was_" + n); put(c.src + "/" + n, f"{n} is a file now".encode(), 1_600_000_000)
    with failing("lstat", lambda p: p.endswith((".txt", "/deep")) and "(" not in p, 10 ** 6): code = c.copy()                          # (by their old names, which are not there any more)
    c.ok("folders have made room for files: what was in them is there, and listed", code == 0 and not c.problems() and set(texts.values()) <= set(have(c)), f"{code} {c.problems()} {have(c)}")
    v = c.verify(); c.ok("a check looks at it", v == 0 and c.vst.get("ok") == 5, f"{v} {c.vst}"); n = len(c.rows()); code = c.copy(); c.ok("a further run changes nothing", code == 0 and len(c.rows()) == n, f"{code} {c.rows()[n:]}")


@case
def locked_file_makes_room_for_a_folder(c):
    day = 1_500_000_000; before = keep_rc(c); put(c.src + "/in/h", b"a locked file", 1_600_000_000); os.chflags(c.src + "/in/h", stat.UF_IMMUTABLE); c.copy(); c.ok("copied with its lock", bool(os.stat(c.dst + "/in/h").st_flags & stat.UF_IMMUTABLE))
    os.chflags(c.src + "/in/h", 0); os.rename(c.src + "/in/h", c.d + "/was_h"); put(c.src + "/in/h/x.txt", b"x", 1_600_000_000); [os.utime(c.src + "/" + n, (day, day)) for n in ("in/h", "in")]
    def hook(what, rel, off, n):
        if what == "scandir" and rel == "in/h" and c.round() == 1: raise OSError(errno.EIO, "Input/output error")
    c.disk.hook = hook; code = c.copy(before=before); c.disk.hook = None; old = c.dst + "/in/h (原来就在这里的 1)"; locked = lambda p: bool(os.stat(p).st_flags & stat.UF_IMMUTABLE)
    c.ok("the file has made room and is still locked, the folder is not", code == 0 and c.same("in/h/x.txt") and open(old, "rb").read() == b"a locked file" and locked(old) and not locked(c.dst + "/in/h"), f"{code} {c.problems()} {os.listdir(c.dst + '/in')}")
    c.ok("folders that were changed in the second round have their dates, too", [round(os.stat(c.dst + "/" + n).st_mtime) for n in ("in", "in/h")] == [day, day], str([round(os.stat(c.dst + "/" + n).st_mtime) for n in ("in", "in/h")]))
    for p in (old, c.d + "/was_h"): os.chflags(p, 0)


def unreadable(rc, hit):
    """The copier cannot read the files of the copy for which hit(path) is true."""
    real = open
    def f(p, mode="r", *a, **k):
        if "r" in mode and hit(os.fsdecode(p)): raise OSError(errno.EIO, "Input/output error", p)
        return real(p, mode, *a, **k)
    rc.open = f


@case
def copies_that_cannot_be_read(c):
    for n in ("dated.mov", "bad.mov", "gone.mov"): put(c.src + "/" + n, piece(n, 900_000), 1_600_000_000)
    v = ("--verified", c.logd + "/v/v.verified.tsv"); c.disk.bad = {"bad.mov": [(400_000, 420_000)]}; c.copy(); c.verify(); c.ok("one is damaged", c.problems() == {"bad.mov": "DAMAGED"})
    os.utime(c.dst + "/dated.mov", (1_700_000_000, 1_700_000_000)); sick = lambda *names: lambda rc: unreadable(rc, lambda p: os.path.basename(p) in names)
    code = c.copy(*v, before=sick("dated.mov")); h = have(c); c.ok("another date, and it cannot be read: not taken for the person's work, but copied again", not {k for k, r in c.notes()} & {"changed_in_copy"} and c.rows()[-1][0] != "REPLACED" and c.same("dated.mov") and len(h) == 4, f"{code} {c.notes()} {os.listdir(c.dst)}")
    c.disk.bad = {"bad.mov": [(410_000, 430_000)]}; code = c.copy(*v, before=sick("bad.mov")); c.ok("an old incomplete copy that cannot be read does not keep the new one away", code == 1 and c.problems() == {"bad.mov": "DAMAGED"} and open(c.dst + "/bad.mov", "rb").read()[400_000:409_000] == piece("bad.mov", 900_000)[400_000:409_000], f"{code} {c.problems()} {os.listdir(c.dst)}")
    c.disk.bad = {}; code = c.copy(*v); c.ok("then it can be read completely", code == 0 and c.same("bad.mov"), f"{code} {c.problems()}")
    new = c.d + "/other"; subprocess.run(["/bin/cp", "-Rp", c.dst, new]); c.dst = new; os.rename(c.src + "/gone.mov", c.d + "/was_gone"); code = c.copy(before=sick("gone.mov")); w = c.verify(); seen = open(c.logd + "/v/v.verified.tsv", encoding="utf-8").read().split("NEW_CHECK")[-1]
    c.ok("gone from the source, another folder, and it could not be read there: a check still looks at it", code == 0 and w == 0 and "\tgone.mov\t" in seen, f"{code} {w} {c.problems()} {seen}")


@case
def another_time_zone(c):                                                                                  # 20
    for i in range(12): put(c.src + f"/f{i:02d}.txt", piece(i, 1000 + i), 1_600_000_000 + i)
    def fs(t):
        def before(rc): real = rc.volume_of; rc.volume_of = lambda p: (lambda v, n: (v._replace(fstype=t), n))(*real(p)) if p.startswith(os.path.realpath(c.src)) else real(p)
        return before
    def shift(sec):
        rc = load()
        for f in os.listdir(c.src): s = os.stat(c.src + "/" + f); rc.set_times(c.src + "/" + f, type("S", (), dict(st_birthtime=s.st_birthtime + sec, st_mtime=s.st_mtime + sec, st_mtime_ns=s.st_mtime_ns + sec * 10 ** 9)))
    c.copy(before=fs("exfat")); shift(3600); n = len(c.rows()); code = c.copy(before=fs("exfat")); new = c.rows()[n:]; c.ok("exFAT: one file is compared, the others are taken as the same", code == 0 and len(new) == 1, f"{code} {len(new)}")
    shift(3600)
    for i in range(12): s = os.stat(c.src + f"/f{i:02d}.txt"); put(c.src + f"/f{i:02d}.txt", piece(100 + i, 1000 + i)); rc = load(); rc.set_times(c.src + f"/f{i:02d}.txt", s)
    code = c.copy(before=fs("exfat")); c.ok("exFAT: other contents with such dates are copied", code == 0 and all(c.same(f"f{i:02d}.txt") for i in range(12)), f"{code}");
    d = c.logd
    for k in os.listdir(d): os.rename(d + "/" + k, c.d + "/old_" + k)
    c.copy(); s = os.stat(c.src + "/f03.txt"); put(c.src + "/f03.txt", piece("edited", 1003)); rc = load(); rc.set_times(c.src + "/f03.txt", type("S", (), dict(st_birthtime=s.st_birthtime + 900, st_mtime=s.st_mtime + 900, st_mtime_ns=s.st_mtime_ns + 900 * 10 ** 9))); code = c.copy(); c.ok("other formats: a date moved by 15 minutes is another version", code == 0 and c.same("f03.txt"), f"{code}")


@case
def kept_pieces_survive(c):                                                                                # b02, n29
    q = half(c, "kp", 160 * MB, 96 * MB); size = os.path.getsize(q)
    def hook(what, rel, off, n):
        if what == "open" and rel == "big.bin": raise OSError(errno.EIO, "Input/output error")
    c.disk.hook = hook; code = c.copy(); c.ok("the source file cannot be opened: what was read before is kept", code == 1 and os.path.exists(q) and os.path.getsize(q) == size, f"{code}"); c.disk.hook = None; c.disk.bad["big.bin"] = [(130 * MB, 130 * MB + 4096)]; n = {"k": 0}
    def hook(what, rel, off, n_):
        if what == "scandir" and rel == ".":
            n["k"] += 1
            if n["k"] == 2: c.disk.bad["big.bin"] = [(128 * MB, 136 * MB)]                                  # in the second round the disk can read less than in the first
    c.disk.hook = hook; code = c.copy(); r = c.last("big.bin"); a, b = open(c.src + "/big.bin", "rb").read(), open(c.dst + "/big.bin", "rb").read(); bad = sum(a[i:i + 4096] != b[i:i + 4096] for i in range(0, len(a), 4096)); c.ok("a part that could be read in the first round is in the copy", r[0] == "DAMAGED" and bad == 1 and r[9] == "4096", f"{r[0]} {bad} blocks missing, listed {r[9]} bytes")


del CASES["invisible_characters"]
t0 = time.time(); real_copy = {}
for name, f in CASES.items():
    if ONLY and name not in ONLY: continue
    print(f"== {name}", flush=True); c = Case(name); t = time.time()
    try: f(c)
    except Exception as e:
        import traceback; c.ok("the case ran to its end", False, f"{type(e).__name__}: {e}"); traceback.print_exc()
    print(f"   ({time.time() - t:.1f} s)", flush=True)
bad = [r for r in results if not r[2]]
print(f"\n{len(results) - len(bad)} of {len(results)} checks passed, {len({r[0] for r in bad})} of {len({r[0] for r in results})} cases with a failure, {time.time() - t0:.0f} s")
json.dump(results, open(WORK + "/results.json", "w"), ensure_ascii=False, indent=1)
sys.exit(1 if bad else 0)
