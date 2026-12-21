#!/usr/bin/python3
"""
dupes_find.py - find files on the Rescue disk that are copies of each other.  Read-only: it never changes, moves or
deletes anything on the disk it looks at.

  dupes_find.py INDEX.tsv OUT_DIR [--full]

  INDEX.tsv  output of mirror_index.py (size, mtime, birthtime, ino, nlink, path relative to $RESCUE_DEST)
  OUT_DIR    gets groups.jsonl (one line per group of copies), hash_cache.jsonl (so a re-run reads nothing twice)
             and progress.log

Which files: 1 MiB or larger; not AppleDouble files (._*); not the raw chunks in _Recovered_from_FreeSpace/carved;
not files inside app/library packages (.photoslibrary, .lrdata, .app ...), whose parts must never be removed one by
one.  Hard links to one file (same inode) count once.

How: same size -> same first 64 KiB -> same sample (the first 4 MiB, the last 4 MiB and 16 x 1 MiB spread evenly
between; files up to 24 MiB are read whole) -> with --full, same BLAKE2b of the whole file.  A group's "method" says
how far it was checked: "whole" (small files read whole, or --full), "sample".  Reads use F_NOCACHE.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, time, hashlib, collections, re, fcntl

ROOT = RP.DEST
MIB = 1 << 20
F_NOCACHE = 48
BUNDLE = re.compile(r"\.(photoslibrary|lrdata|lrcat-data|app|fcpbundle|imovielibrary|tvlibrary|musiclibrary|bundle|"
                    r"framework|aplibrary|migratedphotolibrary|photolibrary)/", re.I)

index, out_dir = sys.argv[1], sys.argv[2]
full = "--full" in sys.argv[3:]
os.makedirs(out_dir, exist_ok=True)
plog = open(os.path.join(out_dir, "progress.log"), "a", encoding="utf-8")


def log(*a):
    s = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(s, flush=True); plog.write(s + "\n"); plog.flush()


def readat(fd, off, n):
    buf = bytearray()
    while n > 0:
        b = os.pread(fd, min(n, 8 * MIB), off)
        if not b:
            break
        buf += b; off += len(b); n -= len(b)
    return bytes(buf)


def opened(path):
    fd = os.open(os.path.join(ROOT, path), os.O_RDONLY)
    try:
        fcntl.fcntl(fd, F_NOCACHE, 1)
    except OSError:
        pass
    return fd


def h_head(path, size):
    fd = opened(path)
    try:
        return hashlib.blake2b(readat(fd, 0, min(size, 64 << 10)), digest_size=16).hexdigest()
    finally:
        os.close(fd)


def h_sample(path, size):
    """whole file if <= 24 MiB, else first 4 MiB + 16 x 1 MiB spread evenly + last 4 MiB"""
    fd = opened(path)
    try:
        h = hashlib.blake2b(digest_size=16)
        if size <= 24 * MIB:
            h.update(readat(fd, 0, size)); return h.hexdigest(), "whole"
        h.update(readat(fd, 0, 4 * MIB))
        step = (size - 9 * MIB) // 17
        for k in range(16):
            h.update(readat(fd, 4 * MIB + step * (k + 1), MIB))
        h.update(readat(fd, size - 4 * MIB, 4 * MIB))
        return h.hexdigest(), "sample"
    finally:
        os.close(fd)


def h_full(path, size):
    fd = opened(path)
    try:
        h = hashlib.blake2b(digest_size=16); off = 0
        while off < size:
            b = os.pread(fd, 8 * MIB, off)
            if not b:
                break
            h.update(b); off += len(b)
        return h.hexdigest()
    finally:
        os.close(fd)


# ---- cache of earlier reads (key: path, size, mtime)
cache_p = os.path.join(out_dir, "hash_cache.jsonl")
cache = {}
if os.path.exists(cache_p):
    for l in open(cache_p, encoding="utf-8", errors="surrogateescape"):
        try:
            d = json.loads(l)
        except ValueError:
            continue
        cache.setdefault((d["path"], d["size"], d["mtime"]), {}).update(d["h"])
cache_f = open(cache_p, "a", encoding="utf-8", errors="surrogateescape")


def cached(f, kind, fn):
    key = (f["path"], f["size"], f["mtime"])
    c = cache.get(key, {})
    if kind in c:
        return c[kind]
    v = fn(f["path"], f["size"])
    cache.setdefault(key, {})[kind] = v
    cache_f.write(json.dumps({"path": f["path"], "size": f["size"], "mtime": f["mtime"], "h": {kind: v}},
                             ensure_ascii=False) + "\n")
    return v


# ---- candidates from the index
by_size = collections.defaultdict(dict)  # size -> ino -> file
skipped = collections.Counter()
with open(index, encoding="utf-8", errors="surrogateescape") as fh:
    next(fh)
    for l in fh:
        s, mt, bt, ino, nl, path = l.rstrip("\n").split("\t", 5)
        s = int(s)
        if s < MIB:
            continue
        if path.startswith("_Recovered_from_FreeSpace/carved/"):
            skipped["carved"] += 1; continue
        if os.path.basename(path).startswith("._"):
            skipped["appledouble"] += 1; continue
        if BUNDLE.search(path + "/"):
            skipped["inside a package"] += 1; continue
        f = {"path": path, "size": s, "mtime": int(mt), "birthtime": int(bt), "ino": int(ino)}
        by_size[s].setdefault(int(ino), f)  # hard links count once
log("skipped:", dict(skipped))
groups = [list(v.values()) for v in by_size.values() if len(v) > 1]
log("same-size groups:", len(groups), "files:", sum(len(g) for g in groups))


def split(groups, kind, fn, label):
    out = []; t0 = time.time(); done = 0; total = sum(len(g) for g in groups); errs = 0
    for g in groups:
        sub = collections.defaultdict(list)
        for f in sorted(g, key=lambda x: x["path"]):
            try:
                v = cached(f, kind, fn)
            except OSError as e:
                errs += 1; log("read error", f["path"], e); continue
            sub[v if not isinstance(v, list) else tuple(v)].append(f)
            done += 1
            if done % 500 == 0:
                log(label, done, "/", total, "files", round(time.time() - t0), "s")
        out += [v for v in sub.values() if len(v) > 1]
    log(label, "done:", len(out), "groups,", sum(len(g) for g in out), "files, read errors", errs, round(time.time() - t0), "s")
    return out


groups = split(groups, "head", h_head, "first 64 KiB")
groups = split(groups, "sample", lambda p, s: list(h_sample(p, s)), "sample")
method = {}
if full:
    groups = split(groups, "full", h_full, "whole file")
for g in groups:
    if full:
        m = "whole"
    else:
        c = cache[(g[0]["path"], g[0]["size"], g[0]["mtime"])]["sample"]
        m = c[1]
    g.sort(key=lambda x: (x["birthtime"], x["path"]))
    method[id(g)] = m
with open(os.path.join(out_dir, "groups.jsonl.part"), "w", encoding="utf-8", errors="surrogateescape") as fo:
    for g in sorted(groups, key=lambda g: -g[0]["size"] * (len(g) - 1)):
        fo.write(json.dumps({"size": g[0]["size"], "copies": len(g), "method": method[id(g)], "files": g},
                            ensure_ascii=False) + "\n")
os.rename(os.path.join(out_dir, "groups.jsonl.part"), os.path.join(out_dir, "groups.jsonl"))
extra = sum(g[0]["size"] * (len(g) - 1) for g in groups)
log("RESULT groups", len(groups), "files", sum(len(g) for g in groups), "space taken by the extra copies GB", round(extra / 1e9, 1))
