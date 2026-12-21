#!/usr/bin/python3
"""
tail_complete2.py - phase 2b: complete cut-off MP4/MOV files whose missing rest still lies on the source disk behind
the part that survived.  Same as tail_complete.py, plus a second way to place the missing clusters:
  contiguous  the clusters right behind the last surviving one, one after the other;
  chain       the same, except that where a freed cluster still carries its old allocation-table link (chkdsk cut the
              file and freed the clusters, but left the link), the link is followed: the file jumped there.
  skip        the same as contiguous, except that clusters which are in use now, or which carry an old link (or end
              mark) of some chain, are passed over: they belonged to another file written at the same time (the two
              files' clusters were interleaved; this file's own links were cleared).
  hybrid      chain where the previous cluster still has its own old link, skip otherwise.
The ways are tried in the order given (--ways); the first one the file's own index PROVES (rules below) is used.  A way
that passes through clusters in use by another file now is not accepted (PROVEN_BUT_CLUSTERS_IN_USE).

  tail_complete2.py DEVICE DUALWALK_DIR CUT_CANDIDATES.tsv CUT_CHECK.tsv COPY_MANIFEST MIRROR_ROOT OUT_ROOT LOG.jsonl
                   [--only RELPATH ...] [--skip-list TSV] [--apply] [--reserve-gb 150] [--ways contiguous,chain]

Hypothesis tested per file: the bytes after the surviving part follow on the disk without a gap, starting in the
cluster after the last surviving one.  It is accepted only if the file's OWN index proves it:
  * the top-level boxes run on from the surviving part to a complete index (moov): either the moov was in the
    surviving part, or a moov box is found exactly where the mdat ends;
  * every frame the index places in the missing part is what the index says, read from the disk at that place:
    H.264/HEVC frames are NAL units that run exactly to the frame end, ProRes frames start with their size and 'icpf',
    AAC frames have a valid first element, DJI metadata frames parse and carry their clock, JPEG samples start FFD8;
  * at least one checked frame lies in the missing part, and not a single checked frame is wrong.
With --apply an accepted file is written to OUT_ROOT/<mirror path> (.partial first, renamed when complete): the surviving
part is copied from the mirror, the rest is read from the raw device (READ-ONLY), with the cut file's dates.
Nothing is written to the source.  LOG.jsonl gets one row per file (verdict, frames checked, bad frames, sha256).
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, mmap, json, time, hashlib, argparse, csv, bisect, unicodedata, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

ap = argparse.ArgumentParser()
for x in ("device", "dualwalk", "cands", "check", "manifest", "mirror", "out", "log"):
    ap.add_argument(x)
ap.add_argument("--only", action="append", default=[])
ap.add_argument("--skip-list", default="")
ap.add_argument("--apply", action="store_true")
ap.add_argument("--reserve-gb", type=float, default=150)
ap.add_argument("--ways", default="contiguous,chain")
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


def norm(path):
    return unicodedata.normalize("NFC", "/".join(c.translate(SFM).rstrip(" .") for c in path.split("/")))


def allocated(c):
    i = c - 2
    return (BM[i >> 3] >> (i & 7)) & 1


# ---------------------------------------------------------------------------------------------------- inputs
first_of = {}
with open(os.path.join(A.dualwalk, "dualwalk.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if p[1] == "f" and p[0] in ("T", "B"):
            first_of.setdefault(p[11], (int(p[2]), int(p[3]), p[7] == "C"))
cands = {r["path"]: r for r in csv.DictReader(open(A.cands, encoding="utf-8", errors="surrogateescape"), delimiter="\t")}
rows = [r for r in csv.DictReader(open(A.check, encoding="utf-8", errors="surrogateescape"), delimiter="\t")
        if r["verdict"] == "NEEDS_MORE" and r["type"] == "isobmff"]
only = set(norm(x) for x in A.only)
if only:
    rows = [r for r in rows if norm(r["path"]) in only]
skip = set()
if A.skip_list and os.path.exists(A.skip_list):
    for r in csv.DictReader(open(A.skip_list, encoding="utf-8", errors="surrogateescape"), delimiter="\t"):
        if r.get("copy_complete", "yes") == "yes":
            skip.add(norm(r.get("damaged") or r.get("path")))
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


def live_runs(first, size, nofat):
    need = -(-size // CS)
    if nofat:
        return [(first, need)]
    runs = [[first, 1]]; c = first; seen = 1
    while seen < need:
        nx = FAT[c]
        if nx >= 0xFFFFFFF8 or nx < 2 or nx >= NF:
            break
        if nx == runs[-1][0] + runs[-1][1]:
            runs[-1][1] += 1
        else:
            runs.append([nx, 1])
        c = nx; seen += 1
    return [tuple(r) for r in runs]


class Source:
    """file bytes: the surviving part from the mirror, everything after it from the disk behind the last cluster"""

    def __init__(self, mirror_file, live, last_cluster):
        self.m = open(mirror_file, "rb"); self.live = live
        self.base = heap + (last_cluster - 2) * CS + CS - (-live % CS)     # disk byte of file offset `live`
        self.cache_off = -1; self.cache = b""

    def disk(self, off, n):
        out = b""
        while n > 0:
            if not (self.cache_off <= off < self.cache_off + len(self.cache)):
                a = (off - self.live) // (32 << 20) * (32 << 20) + self.live
                self.cache = os.pread(fd, 32 << 20, self.base + (a - self.live)); self.cache_off = a
                if not self.cache:
                    break
            k = off - self.cache_off; piece = self.cache[k:k + n]
            out += piece; off += len(piece); n -= len(piece)
        return out

    def read(self, off, n):
        out = b""
        if off < self.live:
            k = min(n, self.live - off); self.m.seek(off); out = self.m.read(k); off += k; n -= k
        if n > 0:
            out += self.disk(off, n)
        return out


class ChainSource:
    """file bytes: the surviving part from the mirror; file cluster j >= L from the disk: the first one right behind the
    last surviving cluster, each next one = the old allocation-table link of the previous cluster when that cluster is
    free now and still carries a link (chkdsk freed the clusters but left the links), else the cluster after it"""

    def __init__(self, mirror_file, live, last_cluster, mode="chain"):
        self.m = open(mirror_file, "rb"); self.live = live; self.L = live // CS
        self.last = last_cluster; self.cl = []; self.jumps = 0; self.mode = mode

    def foreign(self, c):
        """skip / hybrid: a cluster that is in use now, or carries an old link (or end mark) of ANOTHER file's chain"""
        return allocated(c) or FAT[c] != 0

    def cluster_of(self, j):
        k = j - self.L
        while len(self.cl) <= k:
            prev = self.cl[-1] if self.cl else self.last
            nx = prev + 1
            f = FAT[prev] if self.cl else 0
            own_link = 2 <= f < NF and not allocated(prev)
            if self.mode == "chain":
                if own_link and f != nx:
                    nx = f; self.jumps += 1
            elif self.mode == "hybrid" and own_link:
                if f != nx:
                    self.jumps += 1
                nx = f
            else:                               # skip, and hybrid where the previous cluster has no link of its own
                if self.mode in ("skip", "hybrid"):
                    n0 = nx
                    while nx < NF and self.foreign(nx) and nx - n0 < 4096:
                        nx += 1
                    if nx != n0:
                        self.jumps += 1
            if nx >= NF:
                return None
            self.cl.append(nx)
        return self.cl[k]

    cache = None

    def read(self, off, n):
        """the raw device only takes whole-sector reads: whole clusters are read (runs of neighbours at once) and kept"""
        if self.cache is None:
            self.cache = {}
        out = []
        if off < self.live:
            k = min(n, self.live - off); self.m.seek(off); out.append(self.m.read(k)); off += k; n -= k
        while n > 0:
            j = off // CS; c = self.cluster_of(j)
            if c is None:
                break
            if j not in self.cache:
                j2 = j; c2 = c                  # clusters that follow each other on the disk: one read
                while (j2 + 1) * CS < off + n and j2 + 1 - j < 128 and j2 + 1 not in self.cache:
                    cn = self.cluster_of(j2 + 1)
                    if cn != c2 + 1:
                        break
                    j2 += 1; c2 = cn
                if len(self.cache) > 512:
                    self.cache.clear()
                data = os.pread(fd, (j2 - j + 1) * CS, heap + (c - 2) * CS)
                if len(data) < CS:
                    break
                for x in range(j, j2 + 1):
                    self.cache[x] = data[(x - j) * CS:(x - j + 1) * CS]
            blk = self.cache[j]; a = off - j * CS; b = blk[a:a + min(n, CS - a)]
            if not b:
                break
            out.append(b); off += len(b); n -= len(b)
        return b"".join(out)

    def used(self, nclus):
        return [x for x in (self.cluster_of(j) for j in range(self.L, nclus)) if x is not None]


def varint(b, p):
    v = 0; s = 0
    while True:
        if p >= len(b) or s > 63:
            raise ValueError("varint")
        c = b[p]; p += 1; v |= (c & 0x7F) << s; s += 7
        if c < 0x80:
            return v, p


def pb_fields(b):
    p = 0; out = []
    while p < len(b):
        key, p = varint(b, p); fn, wt = key >> 3, key & 7
        if fn == 0:
            raise ValueError("field 0")
        if wt == 0:
            v, p = varint(b, p)
        elif wt == 1:
            v = b[p:p + 8]; p += 8
        elif wt == 5:
            v = b[p:p + 4]; p += 4
        elif wt == 2:
            n, p = varint(b, p)
            if p + n > len(b):
                raise ValueError("length")
            v = b[p:p + n]; p += n
        else:
            raise ValueError("wire type")
        out.append((fn, wt, v))
    return out


def djmd_clock(b):
    for fn, wt, v in pb_fields(b):
        if fn == 3 and wt == 2:
            for fn2, wt2, v2 in pb_fields(v):
                if fn2 == 1 and wt2 == 2:
                    for fn3, wt3, v3 in pb_fields(v2):
                        if fn3 == 2 and wt3 == 0:
                            return v3
    return None


def nal_ok(b, hevc):
    p = 0; end = len(b); cnt = 0
    while p < end:
        if p + 6 > end:
            return False
        ln = int.from_bytes(b[p:p + 4], "big")
        if ln < 2 or p + 4 + ln > end:
            return False
        b0, b1 = b[p + 4], b[p + 5]
        if b0 & 0x80 or (hevc and ((b0 & 1) or (b1 >> 3) or (b1 & 7) == 0)):
            return False
        p += 4 + ln; cnt += 1
    return cnt > 0


VIDEO = ("hvc1", "hev1", "avc1", "avc3")
PRORES = ("apch", "apcn", "apcs", "apco", "ap4h", "ap4x")


PRORES_EXACT = [False]


def check_sample(kind, b):
    if kind in VIDEO:
        return nal_ok(b, kind.startswith("hv"))
    if kind in PRORES:
        if len(b) < 8 or b[4:8] != b"icpf":
            return False
        fs = int.from_bytes(b[:4], "big")
        return fs == len(b) if PRORES_EXACT[0] else fs <= len(b)
    if kind == "mp4a":
        return bool(b) and (b[0] >> 5) in (0, 1, 3, 6)
    if kind == "djmd":
        try:
            return djmd_clock(b) is not None
        except ValueError:
            return False
    if kind in ("jpeg", "mjpa", "mjpg"):
        return b[:2] == b"\xff\xd8"
    if kind == "NR3D":                  # RED/Nikon R3D NE frame: an 'NRAW' box exactly the sample's size, NRFM then NRFH
        return (len(b) >= 32 and int.from_bytes(b[:4], "big") == len(b) and b[4:8] == b"NRAW"
                and b[8:16] == b"\x00\x00\x00\x0cNRFM" and b[24:28] == b"NRFH")
    return None                         # no rule for this kind


TRAILING = (b"moov", b"free", b"skip", b"meta", b"uuid", b"udta", b"wide", b"mdat", b"PICT", b"pnot")


def structure(src, live):
    """top-level boxes from the start, through the surviving part and on (under the hypothesis), and the file end"""
    boxes = []; pos = 0; moov_seen = False
    while True:
        h = src.read(pos, 16)
        if len(h) < 8:
            break
        size, typ = struct.unpack(">I4s", h[:8]); hs = 8
        if size == 1:
            size = struct.unpack(">Q", h[8:16])[0]; hs = 16
        if size == 0 or size < hs or not all(48 <= c <= 122 for c in typ):
            break
        if pos > 0 and typ == b"ftyp":
            break
        if pos >= live and typ not in TRAILING:
            break
        if typ != b"mdat" and size > (4 << 30):
            break
        if pos >= live and moov_seen and typ not in (b"free", b"skip", b"meta", b"uuid", b"udta", b"wide", b"pnot"):
            break
        boxes.append((typ.decode("latin-1"), pos, size))
        moov_seen |= typ == b"moov"
        pos += size
    return boxes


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


def analyze(src, live, last, row, t0):
    """the file's own index decides whether the bytes `src` gives behind the surviving part are the file's"""
    boxes = structure(src, live)
    row["boxes"] = ",".join("%s:%d" % (t, s) for t, p, s in boxes)
    mv = [(p, s) for t, p, s in boxes if t == "moov"]
    if len(mv) != 1 or not any(t == "mdat" for t, p, s in boxes):
        row.update(verdict="NO_INDEX_UNDER_HYPOTHESIS"); return row
    fsize = boxes[-1][1] + boxes[-1][2]
    row["file_bytes"] = fsize
    try:
        moov = src.read(mv[0][0], mv[0][1])
        trs = mp4lib.tracks(moov)
        chunks = mp4lib.file_chunks(trs)
    except Exception as e:
        row.update(verdict="INDEX_UNREADABLE", error=str(e)[:200]); return row
    if not chunks or max(o + b for o, ti, si, n, b in chunks) > fsize:
        row.update(verdict="INDEX_POINTS_OUTSIDE"); return row
    nclus = -(-fsize // CS); behind = nclus - -(-live // CS)
    row["clusters_behind"] = behind
    row["allocated_behind"] = sum(allocated(c) for c in range(last + 1, last + 1 + behind))
    # ProRes: if the frames of the surviving part all carry exactly their own size, demand the same behind the cut
    PRORES_EXACT[0] = False
    pr = [(o, ti, si, n, nb) for o, ti, si, n, nb in chunks if trs[ti].fourcc in PRORES and o + nb <= live][-40:]
    if pr:
        ex = []
        for o, ti, si, n, nb in pr:
            d = src.read(o, nb); p = 0
            for j in range(n):
                ss = trs[ti].sample_size(si + j)
                ex.append(int.from_bytes(d[p:p + 4], "big") == ss); p += ss
        PRORES_EXACT[0] = bool(ex) and all(ex)
        row["prores_exact"] = PRORES_EXACT[0]
    # every frame in (or crossing into) the missing part
    checked = bad = 0; spans = []; kinds = {}
    for off, ti, si, n, nb in chunks:
        if off + nb <= live:
            continue
        if bad >= 20:                   # the hypothesis is wrong somewhere: no need to read the rest
            row["stopped_early"] = True
            break
        t = trs[ti]; kind = t.fourcc
        data = src.read(off, nb); p = 0
        for j in range(n):
            ss = t.bytes_per_frame if (t.const_size == 1 and t.bytes_per_frame) else t.sample_size(si + j)
            if off + p + ss > live:
                ok = check_sample(kind, data[p:p + ss]) if len(data) >= p + ss else False
                if ok is not None:
                    checked += 1; kinds[kind] = kinds.get(kind, 0) + 1
                    if not ok:
                        bad += 1; a = off + p
                        if spans and spans[-1][1] >= a - (8 << 20):
                            spans[-1][1] = a + ss; spans[-1][2] += 1
                        else:
                            spans.append([a, a + ss, 1])
            p += ss
    row.update(checked=checked, bad=bad, kinds=kinds, bad_spans=spans[:10], check_s=round(time.time() - t0, 1))
    if checked == 0:
        row["verdict"] = "NOTHING_TO_CHECK"
    elif bad:
        row["verdict"] = "WRONG_DATA_BEHIND"; row["good_until"] = spans[0][0]
    else:
        row["verdict"] = "PROVEN_BEHIND"
    return row


WAYS = [w for w in A.ways.split(",") if w]
RANK = {"PROVEN_BEHIND": 9, "PROVEN_BUT_CLUSTERS_IN_USE": 6, "WRONG_DATA_BEHIND": 5, "NOTHING_TO_CHECK": 4,
        "NO_INDEX_UNDER_HYPOTHESIS": 3}
rows.sort(key=lambda r: int(r["needed_clusters"]))
TOT = {}
for r in rows:
    path = r["path"]; k = norm(path); t0 = time.time()
    row = dict(path=path)
    if k in skip:
        row.update(verdict="SKIPPED_COMPLETE_COPY_ELSEWHERE"); write_log(row); print(json.dumps(row, ensure_ascii=False)); continue
    if path in done:
        continue
    dst = dst_of.get(k)
    mfile = os.path.join(MIR, dst) if dst else None
    live = int(r["live_bytes"])
    if not mfile or not os.path.isfile(mfile) or os.path.getsize(mfile) != live:
        row.update(verdict="NO_MIRROR_FILE"); write_log(row); print(json.dumps(row, ensure_ascii=False)); continue
    fo = first_of.get(path)
    if not fo:
        row.update(verdict="NO_ENTRY"); write_log(row); continue
    first, _, nofat = fo
    runs = live_runs(first, live, nofat)
    if sum(n for _, n in runs) != -(-live // CS):
        row.update(verdict="LIVE_CHAIN_BROKEN"); write_log(row); print(json.dumps(row, ensure_ascii=False)); continue
    last = runs[-1][0] + runs[-1][1] - 1
    best = None; tried = {}
    for way in WAYS:
        if way != "contiguous" and live % CS:
            continue
        src_w = Source(mfile, live, last) if way == "contiguous" else ChainSource(mfile, live, last, way)
        rw = analyze(src_w, live, last, dict(row), t0)
        rw["way"] = way
        if way != "contiguous" and rw.get("file_bytes"):
            used = src_w.used(-(-rw["file_bytes"] // CS))
            rw["jumps"] = src_w.jumps
            rw["allocated_behind"] = sum(allocated(x) for x in used)
            if rw["verdict"] == "PROVEN_BEHIND" and rw["allocated_behind"]:
                rw["verdict"] = "PROVEN_BUT_CLUSTERS_IN_USE"
        tried[way] = {k_: rw.get(k_) for k_ in ("verdict", "checked", "bad", "good_until", "jumps", "allocated_behind")}
        key = (RANK.get(rw["verdict"], 0), rw.get("good_until") or 0)
        if best is None or key > best[0]:
            best = (key, rw, src_w)
        if rw["verdict"] == "PROVEN_BEHIND":
            break
    if best is None:
        row.update(verdict="NOT_CLUSTER_ALIGNED"); write_log(row); print(json.dumps(row, ensure_ascii=False)); continue
    row = best[1]; src = best[2]; row["tried"] = tried
    fsize = row.get("file_bytes")
    if row["verdict"] == "PROVEN_BEHIND" and A.apply:
        dest = os.path.join(OUT, dst)
        if os.path.lexists(dest):
            row["note"] = "a restored file exists there already"
        elif shutil.disk_usage(OUT).free < fsize + A.reserve_gb * 1e9:
            row["note"] = "not enough free space on the rescue disk"
        else:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = dest + ".partial"; hsh = hashlib.sha256(); pos = 0
            with open(tmp, "wb") as o:
                while pos < fsize:
                    b = src.read(pos, min(32 << 20, fsize - pos))
                    if not b:
                        break
                    o.write(b); hsh.update(b); pos += len(b)
                o.flush(); os.fsync(o.fileno())
            if pos != fsize:
                row["note"] = "short read at %d" % pos
            else:
                st = os.stat(mfile)
                os.rename(tmp, dest)
                set_times(dest, st.st_mtime, getattr(st, "st_birthtime", 0))
                row.update(written=True, sha256=hsh.hexdigest(), dest=os.path.relpath(dest, OUT))
    row["took_s"] = round(time.time() - t0, 1)
    write_log(row)
    TOT[row["verdict"]] = TOT.get(row["verdict"], 0) + 1
    print(json.dumps({k_: v for k_, v in row.items() if k_ not in ("boxes",)}, ensure_ascii=False), flush=True)
print("TOTAL", json.dumps(TOT))
