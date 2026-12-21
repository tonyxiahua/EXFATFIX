#!/usr/bin/python3
"""
r3d_stitch.py - complete cut RED clip segments (.R3D, 'RED2' format) from the raw source disk.  Read-only on the source.

  r3d_stitch.py DEVICE DUALWALK_DIR CUT_CANDIDATES CUT_CHECK COPY_MANIFEST MIRROR_ROOT OUT_ROOT LOG.jsonl
                [--only RELPATH ...] [--apply] [--reserve-gb 150]

An R3D segment is a chain of records, each starting on a 4096-byte boundary:  [length][type][the clip's 40-byte
signature]...  RDI = one video frame (with its frame number), RDA = audio, RDX 1/2 = metadata; at the end come the index
records RII / RIA / RIX 1/2 (offset/4096 and length of every RDI / RDA / RDX 1/2 record) and REOF.

The surviving part of a cut segment is in the mirror.  For the rest, the clusters on the disk behind the last surviving
cluster are tried in two ways: "contiguous" (cluster after cluster) and "chain" (the old allocation-table link where one
exists, else the next cluster).  A way is ACCEPTED only if, record by record, every record header is where the one before
it ends, carries the clip's signature, video frame numbers run on without a gap, the padding between records is zero,
the segment closes with REOF (or REOC / REOB at the end of a clip), and the index records list exactly the offsets and lengths of every record that was walked.
When the next segment of the clip exists, its first frame number must follow this segment's last frame.  Clusters that
are in use by another file now are reported (and the file is then not written).

With --apply an accepted segment is written to OUT_ROOT/<mirror path> (.partial first, renamed when complete): the
surviving part from the mirror, the rest from the disk.  Times are copied from the cut file.
Optional CUT_CANDIDATES columns (12-06): mirror_file = read the surviving part from this file instead (e.g. a partial
piece found in the free space for a 0-byte file), mtime / btime = times to give the written file.  The next segment
is always looked for next to MIRROR_ROOT/<mirror path>.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, mmap, json, time, hashlib, argparse, csv, unicodedata, shutil, re

ap = argparse.ArgumentParser()
for x in ("device", "dualwalk", "cands", "check", "manifest", "mirror", "out", "log"):
    ap.add_argument(x)
ap.add_argument("--only", action="append", default=[])
ap.add_argument("--apply", action="store_true")
ap.add_argument("--reserve-gb", type=float, default=150)
A = ap.parse_args()
OUT = os.path.realpath(A.out); MIR = os.path.realpath(A.mirror)
for p in (OUT, MIR, os.path.realpath(A.log)):
    if RP.on_source(p):
        sys.exit("refusing: %s is on the source volume" % p)
csv.field_size_limit(1 << 30)
fd = os.open(A.device, os.O_RDONLY)
boot = os.pread(fd, 4096, 0)
bps = 1 << boot[108]; CS = bps << boot[109]
heap = struct.unpack_from("<I", boot, 88)[0] * bps
ff = open(os.path.join(A.dualwalk, "fat.bin"), "rb")
FAT = memoryview(mmap.mmap(ff.fileno(), 0, access=mmap.ACCESS_READ)).cast("I")
NF = len(FAT)
bf = open(os.path.join(A.dualwalk, "bitmap.bin"), "rb")
BM = mmap.mmap(bf.fileno(), 0, access=mmap.ACCESS_READ)
SFM = {0xF001 + i: chr(1 + i) for i in range(31)}
SFM.update({0xF020: '"', 0xF021: "*", 0xF022: ":", 0xF023: "<", 0xF024: ">", 0xF025: "?", 0xF026: "\\",
            0xF027: "|", 0xF028: " ", 0xF029: "."})
KNOWN = {b"RDI\x01", b"RDA\x01", b"RDX\x01", b"RDX\x02", b"RII\x01", b"RIA\x01", b"RIX\x01", b"RIX\x02", b"REOF", b"REOC", b"REOB"}
END_TYPES = (b"REOF", b"REOC", b"REOB")       # end of a segment / of a clip / of a one-segment clip
PAGE = 4096
MAXREC = 256 << 20


def norm(path):
    return unicodedata.normalize("NFC", "/".join(c.translate(SFM).rstrip(" .") for c in path.split("/")))


def allocated(c):
    i = c - 2
    return (BM[i >> 3] >> (i & 7)) & 1


def write_log(row):
    with open(A.log, "a", encoding="utf-8", errors="surrogateescape") as lf:
        lf.write(json.dumps(row, ensure_ascii=False) + "\n")


def set_times(dst, mtime, btime):
    try:
        if btime and 0 < btime < time.time():
            os.utime(dst, (btime, btime))
        if mtime and mtime > 0:
            os.utime(dst, (mtime, mtime))
    except OSError:
        pass


class Source:
    """file bytes: the surviving part from the mirror; file cluster j >= live clusters from disk cluster clusters[j-L]"""

    def __init__(self, mirror_file, live, last_cluster, way):
        self.m = open(mirror_file, "rb"); self.live = live; self.L = live // CS
        self.way = way; self.cl = []; self.last = last_cluster; self.cache = {}

    def cluster_of(self, j):
        k = j - self.L
        while len(self.cl) <= k:
            prev = self.cl[-1] if self.cl else self.last
            nx = prev + 1
            if self.way == "chain" and self.cl:          # links only inside the freed part, never out of the live chain
                f = FAT[prev]
                if 2 <= f < NF and not allocated(prev):
                    nx = f
            elif self.way == "chain" and not self.cl:
                nx = self.last + 1
            if nx >= NF:
                return None
            self.cl.append(nx)
        return self.cl[k]

    def read(self, off, n):
        out = b""
        while n > 0:
            if off < self.live:
                k = min(n, self.live - off); self.m.seek(off); b = self.m.read(k)
            else:
                j = off // CS; c = self.cluster_of(j)
                if c is None:
                    break
                if j not in self.cache:
                    if len(self.cache) > 64:
                        self.cache.clear()
                    self.cache[j] = os.pread(fd, CS, heap + (c - 2) * CS)
                blk = self.cache[j]; k = off - j * CS; b = blk[k:k + min(n, CS - k)]
            if not b:
                break
            out += b; off += len(b); n -= len(b)
        return out


def walk(src, live, sig, size_limit):
    """walk the records from offset 0; returns a dict with the outcome"""
    p = 0; recs = []; frames = []; why = ""; end = None; res_end_type = None
    while True:
        if p >= size_limit:
            why = "no REOF before the size limit"; break
        h = src.read(p, 96)
        if len(h) < 96:
            why = "end of the disk"; break
        ln = struct.unpack(">I", h[:4])[0]; t = h[4:8]
        if p == 0:
            if t != b"RED2":
                why = "no RED2 header"; break
            recs.append((p, ln, t)); q = p + ln
        else:
            if t not in KNOWN:
                why = "unknown record %r at %d" % (t, p); break
            if not (48 <= ln <= MAXREC):
                why = "bad record length %d at %d" % (ln, p); break
            if h[8:48] != sig:
                why = "other clip's signature at %d" % p; break
            if t == b"RDI\x01":
                fn = struct.unpack(">I", h[76:80])[0]
                if frames and fn != frames[-1] + 1:
                    why = "frame number %d after %d at %d" % (fn, frames[-1], p); break
                frames.append(fn)
            recs.append((p, ln, t)); q = p + ln
            if t in END_TYPES:
                end = -(-q // PAGE) * PAGE; res_end_type = t.decode("latin1")
                pad = src.read(q, end - q)
                if any(pad):
                    why = "non-zero padding after %s" % res_end_type; end = None
                break
        nxt = -(-q // PAGE) * PAGE
        if nxt > q:
            pad = src.read(q, nxt - q)
            if len(pad) < nxt - q:
                why = "end of the disk"; break
            if any(pad):
                why = "non-zero padding at %d" % q; break
        p = nxt
    res = dict(records=len(recs), frames=len(frames), first_frame=frames[0] if frames else None,
               last_frame=frames[-1] if frames else None, stop=why, end=end, end_type=res_end_type, walked_to=p)
    if end is None:
        return res
    # the index records must list every record exactly
    idx = {}
    for (rp, rl, rt) in recs:
        if rt in (b"RII\x01", b"RIA\x01", b"RIX\x01", b"RIX\x02"):
            b = src.read(rp, rl)
            ent = [struct.unpack(">II", b[i:i + 8]) for i in range(68, rl - 7, 8)]
            idx[rt] = ent
    want = {b"RII\x01": b"RDI\x01", b"RIA\x01": b"RDA\x01", b"RIX\x01": b"RDX\x01", b"RIX\x02": b"RDX\x02"}
    ok = True; notes = []
    for it, rt in want.items():
        have = [(rp // PAGE, rl) for (rp, rl, t) in recs if t == rt]
        got = idx.get(it)
        if got is None:
            if have:
                ok = False; notes.append("%s missing" % it.decode("latin1").strip("\x01"))
            continue
        if got != have:
            ok = False
            notes.append("%s lists %d, walked %d%s" % (it.decode("latin1").strip("\x01"), len(got), len(have),
                                                     "" if len(got) != len(have) else " (offsets/lengths differ)"))
    res.update(index_ok=ok, index_notes=notes, live_frames=sum(1 for (rp, rl, t) in recs if t == b"RDI\x01" and rp + rl <= live))
    return res


# ---------------------------------------------------------------------------------------------------- inputs
cands = {r["path"]: r for r in csv.DictReader(open(A.cands, encoding="utf-8", errors="surrogateescape"), delimiter="\t")}
rows = [r for r in csv.DictReader(open(A.check, encoding="utf-8", errors="surrogateescape"), delimiter="\t")
        if r["type"] == "r3d"]
only = set(norm(x) for x in A.only)
if only:
    rows = [r for r in rows if norm(r["path"]) in only]
want = {norm(r["path"]) for r in rows}
dst_of = {}
with open(A.manifest, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    iP, iD = h.index("relpath"), h.index("dst_relpath")
    for line in f:
        p = line.rstrip("\n").split("\t")
        k = norm(p[iP])
        if k in want:
            dst_of[k] = p[iD] or p[iP]
done = set()
if os.path.exists(A.log):
    for line in open(A.log, encoding="utf-8", errors="surrogateescape"):
        try:
            d = json.loads(line)
            if d.get("written"):
                done.add(d["path"])
        except ValueError:
            pass


def next_segment_first_frame(mfile):
    m = re.match(r"(.*_)(\d{3})\.R3D$", mfile, re.I)
    if not m:
        return None
    nxt = "%s%03d%s" % (m.group(1), int(m.group(2)) + 1, mfile[-4:])
    try:
        with open(nxt, "rb") as f:
            h = f.read(PAGE + 96)
        if h[4:8] != b"RED2" or h[PAGE + 4:PAGE + 8] != b"RDI\x01":
            return None
        return struct.unpack(">I", h[PAGE + 76:PAGE + 80])[0]
    except OSError:
        return None


rows.sort(key=lambda r: int(r["live_bytes"]))
TOT = {}
for r in rows:
    path = r["path"]; k = norm(path); t0 = time.time()
    c = cands.get(path) or {}
    dst = dst_of.get(k, path); mfile = c.get("mirror_file") or os.path.join(MIR, dst)
    row = dict(path=path, dst=dst)
    if path in done:
        continue
    if not os.path.isfile(mfile):
        row["verdict"] = "NO_MIRROR_FILE"; write_log(row); print(json.dumps(row, ensure_ascii=False)); continue
    live = os.path.getsize(mfile); last = int(c.get("last_cluster") or 0)
    row.update(live=live, chain_flag=c.get("chain_flag"), last_cluster=last)
    if live % CS or not last:
        row["verdict"] = "NOT_CLUSTER_ALIGNED"; write_log(row); print(json.dumps(row, ensure_ascii=False)); continue
    with open(mfile, "rb") as f:
        hdr = f.read(1024)
    if hdr[4:8] != b"RED2":
        row["verdict"] = "NO_RED2_HEADER"; write_log(row); print(json.dumps(row, ensure_ascii=False)); continue
    sig = hdr[8:48]
    nff = next_segment_first_frame(os.path.join(MIR, dst))
    row["next_segment_first_frame"] = nff
    best = None; tried = {}
    for way in ("contiguous", "chain"):
        src = Source(mfile, live, last, way)
        res = walk(src, live, sig, 8 << 30)
        res["way"] = way
        if res.get("end"):
            used = [x for x in (src.cluster_of(j) for j in range(live // CS, -(-res["end"] // CS))) if x is not None]
            res["clusters_used"] = len(used); res["clusters_in_use_now"] = sum(allocated(x) for x in used)
            res["runs"] = sum(1 for i, x in enumerate(used) if i == 0 or x != used[i - 1] + 1)
            res["disk_first"] = used[0] if used else None
            res["frames_follow_next_segment"] = (None if nff is None else res["last_frame"] is not None
                                                 and res["last_frame"] + 1 == nff)
        tried[way] = res
        good = (res.get("end") and res.get("index_ok") and res["clusters_in_use_now"] == 0
                and res["frames_follow_next_segment"] is not False)
        if good and best is None:
            best = (way, src, res)
        if way == "contiguous" and best:
            # chain is tried too, only to report whether both ways agree
            pass
    row["tried"] = tried
    if best:
        way, src, res = best
        other = tried["chain" if way == "contiguous" else "contiguous"]
        row.update(verdict="PROVEN" if res["end"] > live else "NOT_CUT", way=way, file_bytes=res["end"],
                   frames=res["frames"], first_frame=res["first_frame"], last_frame=res["last_frame"],
                   end_type=res.get("end_type"),
                   ways_agree=bool(other.get("end") == res["end"] and other.get("index_ok")))
    else:
        ends = [v for v in tried.values() if v.get("end")]
        if any(v.get("index_ok") is False for v in ends):
            row["verdict"] = "INDEX_MISMATCH"
        elif any(v.get("clusters_in_use_now") for v in ends):
            row["verdict"] = "CLUSTERS_IN_USE"
        elif any(v.get("frames_follow_next_segment") is False for v in ends):
            row["verdict"] = "FRAMES_DO_NOT_FOLLOW"
        else:
            row["verdict"] = "NOT_BEHIND"
    if row["verdict"] == "PROVEN" and A.apply:
        fsize = row["file_bytes"]
        dest = os.path.join(OUT, dst)
        if os.path.lexists(dest):
            row["note"] = "a restored file exists there already"
        elif shutil.disk_usage(OUT).free < fsize + A.reserve_gb * 1e9:
            row["note"] = "not enough free space on the rescue disk"
        else:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = dest + ".partial"; hsh = hashlib.sha256(); pos = 0; zero_clusters = 0
            with open(tmp, "wb") as o:
                while pos < fsize:
                    b = src.read(pos, min(32 << 20, fsize - pos))
                    if not b:
                        break
                    if pos + len(b) > live:                # a whole cluster of zeros cannot be inside a frame
                        for i in range(max(0, live - pos), len(b) - CS + 1, CS):
                            if not any(b[i:i + CS]):
                                zero_clusters += 1
                    o.write(b); hsh.update(b); pos += len(b)
                o.flush(); os.fsync(o.fileno())
            row["zero_clusters"] = zero_clusters
            if pos != fsize:
                row["note"] = "short read at %d" % pos
            elif zero_clusters:
                row["note"] = "%d clusters of zeros in the part from the disk: left as .partial" % zero_clusters
                row["verdict"] = "ZERO_CLUSTERS"
            else:
                st = os.stat(mfile)
                os.rename(tmp, dest)
                set_times(dest, float(c.get("mtime") or st.st_mtime), float(c.get("btime") or getattr(st, "st_birthtime", 0)))
                row.update(written=True, sha256=hsh.hexdigest(), dest=os.path.relpath(dest, OUT))
    row["took_s"] = round(time.time() - t0, 1)
    write_log(row)
    TOT[row["verdict"]] = TOT.get(row["verdict"], 0) + 1
    print(json.dumps({k_: v for k_, v in row.items() if k_ != "tried"}, ensure_ascii=False), flush=True)
print("TOTAL", json.dumps(TOT))
