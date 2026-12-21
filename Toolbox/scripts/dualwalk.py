#!/usr/bin/python3
"""
dualwalk.py - READ-ONLY raw walk of the whole exFAT tree in two views at once.

  T = TRUE view  : every directory cluster is read at its real on-disk location.
  M = macOS view : emulates the macOS exFAT driver bug seen on this volume - directory
                   (metadata) I/O at byte offsets >= 2^44 (16 TiB) is done at offset - 2^44.
                   File *data* is always at its true location.

For every directory the two views are parsed and merged; children that exist in only one
view are tagged. The device is opened O_RDONLY only.

Outputs (in OUTDIR):
  fat.bin, bitmap.bin, boot.bin, rootdir.bin   metadata backups
  dualwalk.tsv      one row per file / directory entry
  highdirs.tsv      every directory that owns a cluster beyond the 16 TiB line
  dualwalk.summary.json
"""
import os, sys, struct, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exfat_raw as x

WRAP = 1 << 44
import heapq


class E2(x.Entry):
    __slots__ = ("after_end",)
dev, outdir = sys.argv[1], sys.argv[2]
os.makedirs(outdir, exist_ok=True)
fs = x.ExFAT(dev)
t0 = time.time()


def log(m):
    print(f"[{time.time() - t0:7.1f}s] {m}", flush=True)


# ---- metadata backups + in-memory FAT -------------------------------------------------
boot = fs.pread(0, 24 * fs.bps)
open(os.path.join(outdir, "boot.bin"), "wb").write(boot)
fat_bytes = fs.fat_len * fs.bps
FAT = bytearray()
pos = 0
while pos < fat_bytes:
    n = min(16 << 20, fat_bytes - pos)
    FAT += fs.pread(fs.fat_byte + pos, n); pos += n
open(os.path.join(outdir, "fat.bin"), "wb").write(FAT)
log(f"FAT loaded: {len(FAT)} bytes")
fs.fat = lambda c: struct.unpack_from("<I", FAT, 4 * c)[0]      # serve FAT lookups from memory
fs.load_bitmap()
open(os.path.join(outdir, "bitmap.bin"), "wb").write(fs.bitmap)
open(os.path.join(outdir, "rootdir.bin"), "wb").write(fs.read_cluster(fs.root_cluster))
log(f"bitmap loaded: {len(fs.bitmap)} bytes (first cluster {fs.bitmap_first})")


def is_high(c):
    return fs.coff(c) >= WRAP


def cluster_bytes(c, view, n=None):
    off = fs.coff(c)
    if view == "M" and off >= WRAP:
        off -= WRAP
    return fs.pread(off, fs.csize if n is None else n)


def dir_clusters(first, size, nofat):
    """true cluster list of a directory"""
    if not fs.valid_cluster(first):
        return [], f"first cluster {first} invalid"
    if nofat and size:
        runs, prob = fs.chain(first, size, True)
    else:
        runs, prob = fs.chain(first, None, False, limit=4096)
    out = []
    for s, n in runs:
        out.extend(range(s, s + min(n, 4097 - len(out))))
        if len(out) > 4096:
            return out[:4096], "directory longer than 4096 clusters (capped)"
    return out, prob


def parse_all(data, dir_cluster):
    """Scan EVERY slot (do not stop at the 0x00 end marker); keep only checksum-valid file sets."""
    ents = []; i = 0; n = len(data) // 32; first_end = None; junk = 0
    while i < n:
        o = i * 32; t = data[o]
        if t == 0x00:
            if first_end is None:
                first_end = i
            i += 1; continue
        if t == 0x85:
            sc = data[o + 1]
            if 2 <= sc <= 18 and (i + sc) < n and data[o + 32] == 0xC0:
                setb = data[o: o + 32 * (sc + 1)]
                if x.set_checksum(setb) == x.u16(setb, 2):
                    e = E2()
                    e.deleted = False; e.nsec = sc; e.attr = x.u16(setb, 4)
                    e.ctime, e.ctxt = x.dos_time(x.u32(setb, 8), setb[20], setb[22])
                    e.mtime, e.mtxt = x.dos_time(x.u32(setb, 12), setb[21], setb[23])
                    e.atime = 0
                    s = setb[32:64]
                    e.nofat = bool(s[1] & 2); e.name_hash = x.u16(s, 4)
                    e.valid = x.u64(s, 8); e.first = x.u32(s, 20); e.size = x.u64(s, 24)
                    name = b"".join(setb[32 * k + 2: 32 * k + 32] for k in range(2, sc + 1) if setb[32 * k] == 0xC1)
                    e.name = name[: s[3] * 2].decode("utf-16-le", errors="replace")
                    e.cksum_ok = True; e.dir_cluster = dir_cluster; e.dir_off = o
                    e.after_end = first_end is not None
                    ents.append(e)
                    i += sc + 1
                    continue
            junk += 1; i += 1; continue
        if t >= 0x80 and t not in (0x81, 0x82, 0x83, 0xA0, 0xC0, 0xC1):
            junk += 1
        i += 1
    return ents, first_end, junk


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


stats = dict(dirs=0, files=0, bytes=0, high_dirs=0, only_M_files=0, only_M_bytes=0, only_T_files=0, only_T_bytes=0,
             only_M_dirs=0, only_T_dirs=0, dir_problems=0, reads=0)
out = open(os.path.join(outdir, "dualwalk.tsv"), "w", encoding="utf-8", errors="surrogateescape")
out.write("view\tkind\tfirst_cluster\tsize\tvalid\tmtime\tctime\tchain\tattr\tparent_cluster\tflags\tpath\n")
hd = open(os.path.join(outdir, "highdirs.tsv"), "w", encoding="utf-8", errors="surrogateescape")
hd.write("path\tfound_in\tclusters\thigh_clusters\ttrue_summary\tmac_summary\n")

seen = set()
stack = [(fs.root_cluster, 0, ("", fs.root_cluster, None, False, "B"))]
seq = 0
while stack:
    rel, first, size, nofat, found = heapq.heappop(stack)[2]
    if first in seen:
        out.write(f"-\tLOOP\t{first}\t0\t0\t0\t0\t-\t0\t0\t{esc(rel)}\n"); continue
    seen.add(first)
    clusters, prob = dir_clusters(first, size, nofat)
    if not clusters:
        stats["dir_problems"] += 1
        out.write(f"-\tDIRERR\t{first}\t0\t0\t0\t0\t-\t0\t0\t{esc(rel)}\t{prob}\n"); continue
    stats["dirs"] += 1
    high = [c for c in clusters if is_high(c)]
    # ---- read ----
    tparts = []; mparts = []
    single = len(clusters) == 1
    for c in clusters:
        try:
            if single and not high:
                head = min(65536, fs.csize)
                d = cluster_bytes(c, "T", head); stats["reads"] += 1
                # short read is enough when an end marker is inside it and nothing follows
                if head < fs.csize and not any(d[i] == 0 for i in range(0, head, 32)):
                    d = cluster_bytes(c, "T"); stats["reads"] += 1
                else:
                    # confirm: first 0x00 slot => rest of directory unused by definition
                    pass
            else:
                d = cluster_bytes(c, "T"); stats["reads"] += 1
        except OSError as e:
            d = b"\0" * fs.csize; stats["dir_problems"] += 1
            out.write(f"-\tREADERR\t{c}\t0\t0\t0\t0\t-\t0\t{first}\t{esc(rel)}\t{e}\n")
        tparts.append(d)
        if is_high(c):
            try:
                m = cluster_bytes(c, "M"); stats["reads"] += 1
            except OSError as e:
                m = b"\0" * fs.csize
            mparts.append(m)
        else:
            mparts.append(d)
    tdata = b"".join(tparts)
    if high:
        mdata = b"".join(mparts)
        ents_t, end_t, junk_t = parse_all(tdata, first)
        ents_m, end_m, junk_m = parse_all(mdata, first)
        stats["high_dirs"] += 1
        def summ(ents, end, junk, data):
            return json.dumps(dict(entries=len(ents), first_end=end, junk=junk, zero=not any(data),
                                   after_end=sum(1 for e in ents if e.after_end)), ensure_ascii=False)
        hd.write(f"{esc(rel)}\t{found}\t{len(clusters)}\t{','.join(str(c) for c in high[:12])}\t{summ(ents_t, end_t, junk_t, tdata)}\t{summ(ents_m, end_m, junk_m, mdata)}\n")
        hd.flush()
    else:
        # standard semantics below the line: stop at the end marker
        st = {}
        pe = fs.parse_dir(tdata, first, False, st)
        ents_t = [e for e in pe if e.cksum_ok]
        if st["bad_sets"] or st["unknown_types"]:
            stats["dir_problems"] += 1
            out.write(f"-\tDIRSUSPECT\t{first}\t{len(pe)}\t0\t0\t0\t-\t0\t0\t{esc(rel)}\t{json.dumps(st)}\n")
        ents_m = ents_t
    # ---- merge ----
    merged = {}
    for v, lst in (("T", ents_t), ("M", ents_m)):
        for e in lst:
            k = (e.name, e.first, e.size, e.is_dir)
            if k in merged:
                if v not in merged[k][0]:
                    merged[k][0] += v
            else:
                merged[k] = [v, e]
    for k, (views, e) in merged.items():
        view = "B" if views == "TM" else views
        if found != "B" and view == "B":
            view = found                      # a child of a one-view-only directory inherits that
        r = (rel + "/" + e.name) if rel else e.name
        kind = "d" if e.is_dir else "f"
        fl = ("AE" if getattr(e, "after_end", False) else "") + ("H" if high else "")
        out.write(f"{view}\t{kind}\t{e.first}\t{e.size}\t{e.valid}\t{int(e.mtime)}\t{int(e.ctime)}\t{'C' if e.nofat else 'F'}\t{e.attr:#x}\t{first}\t{fl or '-'}\t{esc(r)}\n")
        if e.is_dir:
            if view == "M": stats["only_M_dirs"] += 1
            if view == "T": stats["only_T_dirs"] += 1
            if fs.valid_cluster(e.first):
                seq += 1
                heapq.heappush(stack, (e.first, seq, (r, e.first, e.size, e.nofat, view)))
        else:
            stats["files"] += 1; stats["bytes"] += e.size
            if view == "M": stats["only_M_files"] += 1; stats["only_M_bytes"] += e.size
            if view == "T": stats["only_T_files"] += 1; stats["only_T_bytes"] += e.size
    if stats["dirs"] % 2000 == 0:
        log(f"dirs={stats['dirs']} files={stats['files']} reads={stats['reads']} high_dirs={stats['high_dirs']} stack={len(stack)}")
        out.flush()

out.close(); hd.close()
stats["elapsed_s"] = round(time.time() - t0)
json.dump(stats, open(os.path.join(outdir, "dualwalk.summary.json"), "w"), indent=1)
log("DONE " + json.dumps(stats))
