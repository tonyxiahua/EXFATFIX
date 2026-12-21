#!/usr/bin/python3
"""
deleted_scan.py - READ-ONLY inventory of *deleted* directory entries (exFAT keeps name, size, first
cluster and dates of a deleted file until the slot is reused) and of entries that sit in deleted or
detached directory clusters.

  deleted_scan.py DEVICE DUALWALK_DIR OUT_DIR

Uses the FAT / bitmap snapshot and the live file list from dualwalk.py. Writes OUT_DIR/deleted.tsv:
  status   deleted           entry marked deleted inside a live directory
           in_deleted_dir    entry (deleted or still marked in-use) found inside a deleted directory
  free/total clusters of the extent according to the bitmap, and how many of them a live file now owns.
"""
import os, sys, struct, time, json, mmap, heapq
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exfat_raw as x

dev, dw, outdir = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(outdir, exist_ok=True)
fs = x.ExFAT(dev)
CS = fs.csize; WRAP = 1 << 44
t0 = time.time()


def log(m):
    print(f"[{time.time() - t0:7.1f}s] {m}", flush=True)


ff = open(os.path.join(dw, "fat.bin"), "rb")
FAT = memoryview(mmap.mmap(ff.fileno(), 0, access=mmap.ACCESS_READ)).cast("I")
fs.fat = lambda c: FAT[c]
bitmap = open(os.path.join(dw, "bitmap.bin"), "rb").read()
CC = fs.cluster_count


def runs_of(first, size, nofat):
    if size <= 0 or first < 2 or first >= CC + 2:
        return []
    need = -(-size // CS)
    if nofat:
        return [(first, min(need, CC + 2 - first))]
    runs = []; c = first; start = first; cnt = 1; seen = 1
    while seen < need:
        nx = FAT[c]
        if nx >= 0xFFFFFFF8 or nx < 2 or nx >= CC + 2:
            break
        if nx == c + 1: cnt += 1
        else: runs.append((start, cnt)); start = nx; cnt = 1
        c = nx; seen += 1
    runs.append((start, cnt))
    return runs


# ---- live reference bitmap + live directory list -------------------------------------------------
ref = bytearray(len(bitmap))


def mark(s, n):
    a = s - 2; b = min(a + n, len(ref) * 8)
    while a < b and (a & 7):
        ref[a >> 3] |= 1 << (a & 7); a += 1
    nb = (b - a) >> 3
    if nb > 0:
        ref[a >> 3: (a >> 3) + nb] = b"\xff" * nb; a += nb * 8
    while a < b:
        ref[a >> 3] |= 1 << (a & 7); a += 1


def unesc(s):
    if "\\" not in s:
        return s
    out = []; i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            out.append({"t": "\t", "n": "\n", "r": "\r", "\\": "\\"}.get(s[i + 1], "\\" + s[i + 1])); i += 2
        else:
            out.append(c); i += 1
    return "".join(out)


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


live_dirs = [("", fs.root_cluster, 0, False, "B")]
live_dir_clusters = {fs.root_cluster}
with open(os.path.join(dw, "dualwalk.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if p[1] not in ("f", "d"):
            continue
        first = int(p[2]); size = int(p[3]); nofat = p[7] == "C"
        for s, n in runs_of(first, size, nofat):
            mark(s, n)
            if p[1] == "d":
                for c in range(s, s + min(n, 4096)):
                    live_dir_clusters.add(c)
        if p[1] == "d":
            live_dirs.append((unesc(p[11]), first, size, nofat, p[0]))
for s, n in runs_of(2, len(bitmap), False):
    mark(s, n)
mark(43, 1); mark(fs.root_cluster, 1)
log(f"live dirs: {len(live_dirs)}")
A = bitmap


def popcount_range(buf, s, n):
    """number of set bits for clusters [s, s+n) in bitmap-like buffer"""
    a = s - 2; b = min(a + n, len(buf) * 8)
    if b <= a:
        return 0
    v = int.from_bytes(buf[a >> 3: (b + 7) >> 3], "little")
    v >>= (a & 7)
    v &= (1 << (b - a)) - 1
    return bin(v).count("1")


def parse_slots(data):
    """Every structurally valid file set in the buffer, live (0x85) or deleted (0x05), checksum-verified."""
    ents = []; i = 0; n = len(data) // 32
    while i < n:
        o = i * 32; t = data[o]
        if t in (0x85, 0x05):
            sc = data[o + 1]
            if 2 <= sc <= 18 and i + sc < n:
                live = t == 0x85
                st_t = 0xC0 if live else 0x40; nm_t = 0xC1 if live else 0x41
                if data[o + 32] == st_t and all(data[o + 32 * k] == nm_t for k in range(2, sc + 1)):
                    setb = bytearray(data[o: o + 32 * (sc + 1)])
                    if not live:
                        for k in range(sc + 1):
                            setb[32 * k] |= 0x80
                    if x.set_checksum(setb) == x.u16(setb, 2):
                        s = setb[32:64]
                        name = b"".join(setb[32 * k + 2: 32 * k + 32] for k in range(2, sc + 1))[: s[3] * 2].decode("utf-16-le", "replace")
                        mt, _ = x.dos_time(x.u32(setb, 12), setb[21], setb[23]); ct, _ = x.dos_time(x.u32(setb, 8), setb[20], setb[22])
                        ents.append(dict(live=live, name=name, attr=x.u16(setb, 4), nofat=bool(s[1] & 2), valid=x.u64(s, 8),
                                         first=x.u32(s, 20), size=x.u64(s, 24), mtime=int(mt), ctime=int(ct)))
                        i += sc + 1
                        continue
        i += 1
    return ents


def read_dir(first, size, nofat, cap=256):
    """-> (true_data, wrapped_data or None)"""
    if nofat and size:
        runs = [(first, min(max(1, -(-size // CS)), cap))]
    else:
        runs = []; c = first; n = 0
        while n < cap:
            runs.append((c, 1)); n += 1
            nx = FAT[c]
            if nx >= 0xFFFFFFF8 or nx < 2 or nx >= CC + 2:
                break
            c = nx
    t = []; m = []; high = False
    single = len(runs) == 1 and runs[0][1] == 1
    for s, n in runs:
        for c in range(s, s + n):
            off = fs.coff(c)
            if single and off < WRAP and CS > 65536:
                d = fs.pread(off, 65536)             # entries (live or deleted) never sit behind the end marker
                if not any(d[i] == 0 for i in range(0, 65536, 32)):
                    d = fs.pread(off, CS)
            else:
                d = fs.pread(off, CS)
            t.append(d)
            if off >= WRAP:
                high = True; m.append(fs.pread(off - WRAP, CS))
            else:
                m.append(d)
    return b"".join(t), (b"".join(m) if high else None)


out = open(os.path.join(outdir, "deleted.tsv"), "w", encoding="utf-8", errors="surrogateescape")
out.write("status\tkind\tview\tfirst_cluster\tsize\tvalid\tchain\tmtime\tctime\tclusters\tfree_in_bitmap\towned_by_live\tpath\n")
stats = dict(deleted_files=0, deleted_bytes=0, deleted_dirs=0, in_deleted_dir_files=0, in_deleted_dir_bytes=0,
             fully_free_files=0, fully_free_bytes=0, explored_deleted_dirs=0)
seen_del_dirs = set()


def record(status, e, view, path):
    kind = "d" if e["attr"] & 0x10 else "f"
    rs = runs_of(e["first"], e["size"], e["nofat"]) if kind == "f" else runs_of(e["first"], e["size"] or CS, e["nofat"])
    tot = sum(n for s, n in rs); need = -(-e["size"] // CS) if e["size"] else 0
    free = sum(n - popcount_range(A, s, n) for s, n in rs)
    owned = sum(popcount_range(ref, s, n) for s, n in rs)
    out.write(f"{status}\t{kind}\t{view}\t{e['first']}\t{e['size']}\t{e['valid']}\t{'C' if e['nofat'] else 'F'}\t{e['mtime']}\t{e['ctime']}\t{need}\t{free}\t{owned}\t{esc(path)}\n")
    if kind == "f":
        if status == "deleted":
            stats["deleted_files"] += 1; stats["deleted_bytes"] += e["size"]
        else:
            stats["in_deleted_dir_files"] += 1; stats["in_deleted_dir_bytes"] += e["size"]
        if need and tot >= need and owned == 0:
            stats["fully_free_files"] += 1; stats["fully_free_bytes"] += e["size"]
    else:
        stats["deleted_dirs"] += 1


def explore_deleted(path, e, depth):
    first = e["first"]
    if depth > 24 or first < 2 or first >= CC + 2 or first in seen_del_dirs or first in live_dir_clusters:
        return
    if popcount_range(ref, first, 1):
        return                       # the cluster now belongs to a live file
    seen_del_dirs.add(first)
    try:
        t, m = read_dir(first, e["size"], e["nofat"], cap=64)
    except OSError:
        return
    stats["explored_deleted_dirs"] += 1
    for view, data in (("T", t), ("M", m)):
        if data is None:
            continue
        for c in parse_slots(data):
            p = path + "/" + c["name"]
            record("in_deleted_dir", c, view, p)
            if c["attr"] & 0x10:
                explore_deleted(p, c, depth + 1)


live_dirs.sort(key=lambda d: d[1])
for idx, (path, first, size, nofat, view) in enumerate(live_dirs):
    try:
        t, m = read_dir(first, size, nofat)
    except OSError as ex:
        log(f"read error {ex} in {path!r}"); continue
    for v, data in (("T", t), ("M", m)):
        if data is None:
            continue
        for e in parse_slots(data):
            if e["live"]:
                continue
            p = (path + "/" + e["name"]) if path else e["name"]
            record("deleted", e, v if m is not None else "B", p)
            if e["attr"] & 0x10:
                explore_deleted(p, e, 1)
    if idx % 4000 == 0:
        log(f"{idx}/{len(live_dirs)} dirs; " + json.dumps(stats)); out.flush()
out.close()
stats["elapsed_s"] = round(time.time() - t0)
json.dump(stats, open(os.path.join(outdir, "deleted.summary.json"), "w"), indent=1)
log("DONE " + json.dumps(stats))
