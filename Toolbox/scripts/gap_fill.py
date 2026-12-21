#!/usr/bin/python3
"""
gap_fill.py - complete cut MP4/MOV files whose index (moov) was at the END, with the orphan moov that moov_match.py
proved to belong to the file.  Read-only on the source device; writes only with --apply.

  gap_fill.py DEVICE DUALWALK_DIR MOOV_MATCH.tsv COPY_MANIFEST MIRROR_ROOT OUT_ROOT REVIEW_ROOT LOG.jsonl
              [--apply] [--only PATH] [--window 8192] [--max-head-scans 12] [--max-lost 64] [--reserve-gb 150]

The end of the file is anchored at the moov's cluster M (= file cluster Jm, where the mdat ends).  Its last part is
placed by whichever of these reaches further back, every tested frame checking out there:
  chain   the old FAT links followed backward from M (a link used only when exactly one free cluster points to it)
  contig  the clusters right before M, one after the other
The part between the cut and that tail is placed cluster by cluster going forward from the cut: the next cluster on the
disk, passing over clusters in use or carrying another chain's link, following the previous cluster's own old link
where it has one.  Every video frame from the one across the cut to the last is checked whole where the placement puts
it (H.264/HEVC: NAL units chaining exactly to the frame end with valid headers; ProRes: every slice header; R3D NE:
'NRAW' box of exactly the frame size).  When a frame fails, the cluster where it fails is searched for among free
clusters: first the one that would continue the tail backward, then +-window around the previous cluster, then the
window before the tail; a candidate must make this frame and the next two check out.  When nothing near fits, the
cluster is looked for among the heads of all old free chains (after a broken link the rest of the file is often its own
old chain); when the failed header runs on into the next cluster, that one is searched too.  When nothing anywhere fits
(the place was reused by a later file), the cluster is given up: written as zeros, every frame with bytes in it listed
as damaged with its play time (at most --max-lost per file, at most --max-lost-in-a-row in a row, default 3).
PROVEN files go to OUT_ROOT; files with lost clusters, or with clusters no check could pin (between the last checked
point and a jump), go to REVIEW_ROOT (never merged automatically).
Written: surviving part (mirror) + placed clusters + the moov as read.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, mmap, json, time, hashlib, argparse, csv, unicodedata, shutil, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib, prores_check

ap = argparse.ArgumentParser()
for x in ("device", "dualwalk", "matches", "manifest", "mirror", "out", "review", "log"):
    ap.add_argument(x)
ap.add_argument("--apply", action="store_true")
ap.add_argument("--only", action="append", default=[])
ap.add_argument("--window", type=int, default=8192)
ap.add_argument("--max-head-scans", type=int, default=12, help="searches over all old chain heads per file")
ap.add_argument("--max-lost", type=int, default=64, help="clusters per file that may be given up as reused")
ap.add_argument("--max-lost-in-a-row", type=int, default=3,
                help="(12-06) clusters in a row that may be given up; more only where the tail is pinned from the "
                     "moov side anyway, e.g. a hole of reused clusters between the found part and the tail")
ap.add_argument("--reserve-gb", type=float, default=150)
A = ap.parse_args()
OUT = os.path.realpath(A.out); MIR = os.path.realpath(A.mirror); REVR = os.path.realpath(A.review)
for p in (OUT, MIR, REVR, os.path.realpath(A.log)):
    if RP.on_source(p):
        sys.exit("refusing: %s is on the source volume" % p)
csv.field_size_limit(1 << 30)
fd = os.open(A.device, os.O_RDONLY)
boot = os.pread(fd, 4096, 0)
bps = 1 << boot[108]; CS = bps << boot[109]
heap = struct.unpack_from("<I", boot, 88)[0] * bps
ff = open(os.path.join(A.dualwalk, "fat.bin"), "rb")
FATMM = mmap.mmap(ff.fileno(), 0, access=mmap.ACCESS_READ)
FAT = memoryview(FATMM).cast("I")
NF = len(FAT)
bf = open(os.path.join(A.dualwalk, "bitmap.bin"), "rb")
BM = mmap.mmap(bf.fileno(), 0, access=mmap.ACCESS_READ)
SFM = {0xF001 + i: chr(1 + i) for i in range(31)}
SFM.update({0xF020: '"', 0xF021: "*", 0xF022: ":", 0xF023: "<", 0xF024: ">", 0xF025: "?", 0xF026: "\\",
            0xF027: "|", 0xF028: " ", 0xF029: "."})
NALK = ("hvc1", "hev1", "avc1", "avc3")
PRORES = ("apch", "apcn", "apcs", "apco", "ap4h", "ap4x")
random.seed(2)


def norm(path):
    return unicodedata.normalize("NFC", "/".join(c.translate(SFM).rstrip(" .") for c in path.split("/")))


def allocated(c):
    i = c - 2
    return (BM[i >> 3] >> (i & 7)) & 1


def foreign(c):
    return allocated(c) or FAT[c] != 0


REV = None


def preds(c):
    """FREE clusters whose old FAT entry points to c"""
    global REV
    if REV is None:
        REV = {}
        for x, v in enumerate(FAT):
            if v != x + 1 and 2 <= v < NF and x >= 2 and not allocated(x):
                o = REV.get(v)
                REV[v] = x if o is None else (o + [x] if isinstance(o, list) else [o, x])
    out = [c - 1] if c - 1 >= 2 and FAT[c - 1] == c and not allocated(c - 1) else []
    o = REV.get(c)
    if o is not None:
        out.extend(o if isinstance(o, list) else [o])
    return out


def chain_back(M, steps):
    seq = [M]; c = M
    for _ in range(steps):
        ps = preds(c)
        if len(ps) != 1:
            break
        c = ps[0]; seq.append(c)
    seq.reverse()
    return seq


def check_nal(b, hevc):
    """(None, -) good; else (offset of the first bad NAL unit, offset of the last good one or None)"""
    p = 0; end = len(b); prev = None
    while p < end:
        if p + 6 > end:
            return p, prev
        ln = int.from_bytes(b[p:p + 4], "big")
        if ln < 2 or p + 4 + ln > end:
            return p, prev
        b0, b1 = b[p + 4], b[p + 5]
        if b0 & 0x80 or (hevc and ((b0 & 1) or (b1 >> 3) or (b1 & 7) == 0)):
            return p, prev
        prev = p; p += 4 + ln
    return None, prev


def check(kind, b, size):
    if len(b) < size:
        return len(b), None
    if kind in NALK:
        return check_nal(b, kind.startswith("hv"))
    if kind in PRORES:
        r = prores_check.frame_bad(b, size)
        if r in (8, 16):      # a field of the frame header: the frame start is what is wrong
            r = 0
        return (None, None) if r is None else (r, None)
    if kind == "NR3D":
        ok = (int.from_bytes(b[:4], "big") == size and b[4:8] == b"NRAW"
              and b[8:16] == b"\x00\x00\x00\x0cNRFM" and b[24:28] == b"NRFH")
        return (None, None) if ok else (0, None)
    return None, None


def head_ok(kind, blk, o, frame_start=False):
    """quick test of a candidate cluster: does a NAL unit / frame / ProRes slice start at offset o of it?"""
    if kind in NALK:
        if o + 6 > len(blk):
            return True
        ln = int.from_bytes(blk[o:o + 4], "big"); b0, b1 = blk[o + 4], blk[o + 5]
        if ln < 2 or b0 & 0x80:
            return False
        if kind.startswith("hv") and ((b0 & 1) or (b1 >> 3) or (b1 & 7) == 0):
            return False
        return True
    if kind in PRORES:
        if frame_start:
            return o + 8 > len(blk) or blk[o + 4:o + 8] == b"icpf"
        if o + 2 > len(blk):
            return True
        if (blk[o] & 7) or (blk[o] >> 3) < 6:
            return False
        return (blk[o] >> 3) >= 8 or 1 <= blk[o + 1] <= 224        # picture header (size >= 8) / slice header
    if kind == "NR3D":
        return o + 8 > len(blk) or blk[o + 4:o + 8] == b"NRAW"
    return True


ZERO = bytes(CS)
HEADS = []
_hp = os.path.join(A.dualwalk, "chains_cache.pkl")
if os.path.exists(_hp):
    import pickle
    HEADS = sorted(set(c[0] for c in pickle.load(open(_hp, "rb"))))


def head_scan(kind, o, frame_start, X, i, frames, P, used_set):
    """the first cluster after a broken link is the head of an old chain: test every free chain head (one small read
    each, in disk order) for a frame/NAL start at offset o, then fully: this frame and the next two must check out"""
    if o + 8 > CS or not HEADS:
        return None, 0
    sec0 = o // 4096 * 4096; so = o - sec0; nb = 8192 if so + 8 > 4096 else 4096
    passed = []
    for h in HEADS:
        if h in used_set or allocated(h):
            continue
        if head_ok(kind, os.pread(fd, nb, heap + (h - 2) * CS + sec0), so, frame_start):
            passed.append(h)
    off, ss, kind_ = frames[i][:3]; tested = 0
    for h in passed:
        save = list(P.cl); save_j = P.jumps; P.pin(X, h); tested += 1
        good = check(kind_, P.read(off, ss), ss)[0] is None
        for f2 in frames[i + 1:i + 3]:
            if not good:
                break
            good = check(f2[2], P.read(f2[0], f2[1]), f2[1])[0] is None
        if good:
            return h, tested
        P.cl = save; P.jumps = save_j
    return None, tested


def near_search(X, filt, o, fstart, i, frames, P, tail, Jb, tail_set, last):
    """search free clusters for file cluster X: the one that would continue the tail backward, then +-window around
    the last placed cluster before X, then the window before the tail.  With filt, a candidate must first show a
    NAL / frame / slice header at offset o.  A candidate must make frame i and the next two check out."""
    off, ss, kind = frames[i][:3]
    L = P.L
    used_set = set(P.cl[:X - L]) | tail_set
    prev_disk = P.last_real(X - L) if X - 1 >= L else last
    t0c = tail.get(Jb)
    spans = []
    if t0c is not None:
        spans.append((t0c - (Jb - X), t0c - (Jb - X) + 1))
    spans.append((prev_disk + 1, prev_disk + 1 + A.window))
    spans.append((prev_disk - A.window, prev_disk))
    if t0c is not None:
        spans.append((t0c - A.window, t0c))
    tested = 0
    for lo_, hi_ in spans:
        c = max(2, lo_); hi_ = min(NF, hi_)
        while c < hi_:
            nblk = min(64, hi_ - c)
            data = os.pread(fd, nblk * CS, heap + (c - 2) * CS)
            for kk in range(nblk):
                cc = c + kk
                blk = data[kk * CS:(kk + 1) * CS]
                if filt and not head_ok(kind, blk, o, fstart):
                    continue
                if allocated(cc) or cc in used_set:
                    continue
                P.cache[cc] = blk; tested += 1
                save = list(P.cl); save_j = P.jumps; P.pin(X, cc)
                good = check(kind, P.read(off, ss), ss)[0] is None
                for f2 in frames[i + 1:i + 3]:
                    if not good:
                        break
                    good = check(f2[2], P.read(f2[0], f2[1]), f2[1])[0] is None
                if good:
                    return cc, tested
                P.cl = save; P.jumps = save_j
            c += nblk
    return None, tested


def straddles(kind, b, bad, off, boundary):
    """does the structure whose check failed (at offset bad of the frame at off) run on past the offset boundary?"""
    q = off + bad
    if kind in NALK:
        return q + 6 > boundary
    if kind in PRORES:
        if bad == 0:
            return q + 28 > boundary
        fhs = int.from_bytes(b[8:10], "big") if len(b) >= 10 else -1
        if bad == 8 + fhs and bad + 8 <= len(b) and len(b) >= 28:      # picture header + slice size table
            w = int.from_bytes(b[16:18], "big"); h = int.from_bytes(b[18:20], "big")
            inter = (b[20] >> 2) & 3; phs = b[bad] >> 3; log2s = (b[bad + 7] >> 4) & 3
            wmb = (w + 15) >> 4; hmb = ((h + 15) >> 4) if not inter else ((h + 31) >> 5)
            ns = ((wmb >> log2s) + bin(wmb & ((1 << log2s) - 1)).count("1")) * hmb
            return q + phs + 2 * ns > boundary
        return q + 8 > boundary
    if kind == "NR3D":
        return q + 28 > boundary
    return False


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


def live_last(first, size, nofat):
    need = -(-size // CS)
    if nofat:
        return first + need - 1, need
    c = first; seen = 1
    while seen < need:
        nx = FAT[c]
        if nx >= 0xFFFFFFF8 or nx < 2 or nx >= NF:
            break
        c = nx; seen += 1
    return c, seen


class Tail:
    """file cluster j in [lo, hi] -> disk cluster fmap(j)"""

    def __init__(self, fmap, lo, hi):
        self.fmap = fmap; self.lo = lo; self.hi = hi

    def get(self, j):
        return self.fmap(j) if self.lo <= j <= self.hi else None

    def clusters(self):
        return set(self.fmap(j) for j in range(self.lo, self.hi + 1))


class Placement:
    """file cluster j: j < L from the mirror; L <= j < Jb proposed going forward (pins allowed); j >= Jb the tail"""

    def __init__(self, mfile, live, last, tail, Jb, mpos, moov):
        self.m = open(mfile, "rb"); self.live = live; self.L = live // CS; self.last = last
        self.tail = tail; self.Jb = Jb; self.mpos = mpos; self.moov = moov; self.size = mpos + len(moov)
        self.cl = []; self.cache = {}; self.jumps = 0

    def propose_next(self, prev, first=False):
        nx = prev + 1
        if not first:
            f = FAT[prev]
            if 2 <= f < NF and not allocated(prev):
                return f
        n0 = nx
        while nx < NF and foreign(nx) and nx - n0 < 4096:
            nx += 1
        return nx

    def last_real(self, k):
        """the last placed disk cluster before file cluster L + k that is not a lost one (or the cut's)"""
        for c in reversed(self.cl[:k]):
            if c:
                return c
        return self.last

    def cluster_of(self, j):
        """disk cluster of file cluster j; 0 = a lost cluster (its place was reused: written as zeros)"""
        if j >= self.Jb:
            return self.tail.get(j)
        k = j - self.L
        while len(self.cl) <= k:
            if not self.cl:
                nx = self.propose_next(self.last, first=True)
            elif self.cl[-1] == 0:                  # after a lost cluster there is no link to follow
                nx = self.propose_next(self.last_real(len(self.cl)), first=True)
            else:
                nx = self.propose_next(self.cl[-1])
            if nx >= NF:
                return None
            if self.cl and nx != self.cl[-1] + 1:
                self.jumps += 1
            self.cl.append(nx)
        return self.cl[k]

    def pin(self, j, c):
        k = j - self.L
        del self.cl[k:]
        if self.cl and c != self.cl[-1] + 1:
            self.jumps += 1
        self.cl.append(c)

    def block(self, c):
        if c == 0:
            return ZERO
        b = self.cache.get(c)
        if b is None:
            if len(self.cache) > 1024:
                self.cache.clear()
            b = os.pread(fd, CS, heap + (c - 2) * CS)
            self.cache[c] = b
        return b

    def read(self, off, n):
        out = []
        n = min(n, self.size - off)
        if off < self.live and n > 0:
            k = min(n, self.live - off); self.m.seek(off); out.append(self.m.read(k)); off += k; n -= k
        while n > 0 and off < self.mpos:
            j = off // CS; c = self.cluster_of(j)
            if c is None:
                break
            blk = self.block(c); a = off - j * CS; k = min(n, CS - a, self.mpos - off)
            out.append(blk[a:a + k]); off += k; n -= k
        if n > 0 and off >= self.mpos:
            a = off - self.mpos; out.append(self.moov[a:a + n])
        return b"".join(out)


# ---------------------------------------------------------------------------------------------------- inputs
rows = [r for r in csv.DictReader(open(A.matches, encoding="utf-8", errors="surrogateescape"), delimiter="\t")
        if r["verdict"] == "MATCH"]
only = {norm(x) for x in A.only}
if only:
    rows = [r for r in rows if norm(r["path"]) in only]
want = {norm(r["path"]) for r in rows}
first_of = {}
with open(os.path.join(A.dualwalk, "dualwalk.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if p[1] == "f" and p[0] in ("T", "B") and norm(p[11]) in want:
            first_of.setdefault(norm(p[11]), (int(p[2]), int(p[3]), p[7] == "C"))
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
                done.add(norm(d["path"]))
        except ValueError:
            pass
by_path = {}
for r in rows:
    by_path.setdefault(norm(r["path"]), []).append(r)

TOT = {}
for k, cands in sorted(by_path.items(), key=lambda kv: int(kv[1][0]["mpos"])):
    if k in done:
        continue
    t0 = time.time(); path = cands[0]["path"]
    row = dict(path=path)

    def finish(verdict, **kw):
        row.update(verdict=verdict, took_s=round(time.time() - t0, 1), **kw)
        write_log(row); TOT[verdict] = TOT.get(verdict, 0) + 1
        print(json.dumps({x: y for x, y in row.items() if x != "search_log"}, ensure_ascii=False), flush=True)
    fo = first_of.get(k)
    dst = dst_of.get(k, path); mfile = os.path.join(MIR, dst)
    live = os.path.getsize(mfile) if os.path.isfile(mfile) else -1
    if fo is None or live <= 0 or live % CS:
        finish("NO_USABLE_MIRROR_FILE"); continue
    L = live // CS
    last, seen = live_last(fo[0], live, fo[2])
    if seen != L:
        finish("LIVE_CHAIN_BROKEN"); continue
    # ------------------------------------------------ choose the candidate moov and its tail placement
    best = None
    for r in cands:
        M = int(r["moov_cluster"]); msize = int(r["moov_size"]); mpos = int(r["mpos"])
        o = mpos % CS; Jm = mpos // CS
        raw = os.pread(fd, -(-(o + msize) // CS) * CS, heap + (M - 2) * CS); moov = raw[o:o + msize]
        if moov[4:8] != b"moov" or struct.unpack_from(">I", moov, 0)[0] != msize:
            continue
        trs = mp4lib.tracks(moov)
        frames = []
        for off, ti, si, n, nb in mp4lib.file_chunks(trs):
            tr = trs[ti]
            if not (tr.fourcc in NALK or tr.fourcc in PRORES or tr.fourcc == "NR3D"):
                continue
            p = off
            for q in range(n):
                ss = tr.sample_size(si + q)
                if p + ss > live:
                    frames.append((p, ss, tr.fourcc, ti, si + q))
                p += ss
        frames.sort()
        seq = chain_back(M, Jm - L)
        j0 = Jm - len(seq) + 1
        options = [("chain", j0, lambda j, seq=seq, j0=j0: seq[j - j0])]
        options.append(("contig", max(L, Jm - (M - 2)), lambda j, M=M, Jm=Jm: M - (Jm - j)))
        for name, jlo, fmap in options:
            # how far back does this placement hold?  binary search over the frames that lie inside it
            PT = Placement(mfile, live, last, Tail(fmap, jlo, Jm), jlo, mpos, moov)

            def ok(i, PT=PT):
                p, ss, kind = frames[i][:3]
                return check(kind, PT.read(p, ss), ss)[0] is None
            inside = [i for i, f in enumerate(frames) if jlo <= L or f[0] >= jlo * CS]
            if not inside or not ok(len(frames) - 1):
                continue
            lo, hi = inside[0] - 1, len(frames) - 1
            if ok(inside[0]):
                hi = inside[0]
            else:
                while hi - lo > 1:
                    mid = (lo + hi) // 2
                    if ok(mid):
                        hi = mid
                    else:
                        lo = mid
            i0 = hi
            tests = list(range(i0, min(len(frames), i0 + 10))) + [random.randrange(i0, len(frames)) for _ in range(40)]
            if not all(ok(i) for i in tests):
                continue
            # the tail starts at the cluster where frame i0 starts (a frame checking out there pins that cluster),
            # or at the cut when frame i0 is the one across the cut
            Jb = L if frames[i0][0] < live else max(jlo, frames[i0][0] // CS)
            cand = (Jb, name, M, msize, mpos, moov, trs, frames, Tail(fmap, Jb, Jm))
            if best is None or Jb < best[0]:
                best = cand
    if best is None:
        finish("NO_TAIL_HOLDS"); continue
    Jb, tname, M, msize, mpos, moov, trs, frames, tail = best
    Jm = mpos // CS
    row.update(moov_cluster=M, mpos=mpos, live=live, file_bytes=mpos + msize, tail_kind=tname, tail_from=Jb * CS,
               codec=",".join(t.fourcc for t in trs))
    # ------------------------------------------------ forward placement + search through the gap
    P = Placement(mfile, live, last, tail, Jb, mpos, moov)
    tail_set = None; head_scans = 0; lost = []; damaged = []; heads_failed_in_a_row = 0; lost_in_a_row = 0
    searches = []; unpinned = 0; verified_j = L - 1; status = "PROVEN"; i = 0
    while i < len(frames):
        off, ss, kind = frames[i][:3]
        b = P.read(off, ss)
        bad, prev_ok = check(kind, b, ss)
        if bad is None:
            verified_j = max(verified_j, (off + ss - 1) // CS); i += 1
            continue
        q = off + bad; X = q // CS
        if X < L:
            status = "BAD_FRAME_IN_SURVIVING_PART"; break
        if X in lost:
            # a frame that starts before a lost cluster and runs into it: damaged, go on behind the lost cluster
            damaged.append(i); i += 1
            continue
        if X >= Jb:
            # the failure shows inside the tail: the wrong cluster is the last placed one before the tail
            X = Jb - 1
            if X < L or X in lost or (searches and searches[-1]["file_cluster"] == X):
                status = "JOIN_WITH_TAIL_FAILS"; break
        if searches and searches[-1]["file_cluster"] == X and searches[-1]["at"] == q:
            status = "LOOP"; break
        checked_j = max(verified_j, (off + prev_ok) // CS if prev_ok is not None else verified_j)
        if tail_set is None:
            tail_set = tail.clusters()
        o = (q - X * CS) if q // CS == X else 0
        fstart = (q == off)
        found, tested = near_search(X, q // CS == X, o, fstart, i, frames, P, tail, Jb, tail_set, last)
        how = "near" if found is not None else ""
        if found is None and q // CS == X and head_scans < A.max_head_scans and heads_failed_in_a_row < 2:
            # the cluster after a broken link heads an old chain of its own: try every chain head
            head_scans += 1
            found, th = head_scan(kind, o, fstart, X, i, frames, P, set(P.cl[:X - L]) | tail_set)
            tested += th; how = "chain head" if found is not None else ""
            heads_failed_in_a_row = 0 if found is not None else heads_failed_in_a_row + 1
        nxt = X + 1
        strad = (q // CS == X and nxt < Jb and nxt not in lost and (off + ss - 1) // CS >= nxt
                 and straddles(kind, b, bad, off, nxt * CS))
        if found is None and strad:
            # the structure that failed runs on into the next cluster (a NAL/slice header across the boundary, a
            # ProRes slice size table): perhaps the next cluster is the wrong one
            found, t2 = near_search(nxt, False, 0, False, i, frames, P, tail, Jb, tail_set, last)
            tested += t2
            if found is not None:
                how = "near, next cluster"
        gap = X - 1 - checked_j
        searches.append(dict(file_cluster=nxt if how == "near, next cluster" else X, at=q, found=found, how=how,
                             tested=tested, unpinned_before=max(0, gap)))
        if found is not None:
            lost_in_a_row = 0; heads_failed_in_a_row = 0
        else:
            lost_in_a_row += 1
            if len(lost) < A.max_lost and L <= X < Jb and lost_in_a_row <= A.max_lost_in_a_row:
                # give this cluster up (its place was reused, nothing anywhere continues the frame there): it is
                # written as zeros, the frames touching it are listed as damaged, and the search goes on behind it
                # (when the failed structure runs on into the next cluster and this one already held a whole good
                # frame's data, the next one is the more likely reused one)
                lx = nxt if strad and X <= verified_j else X
                P.pin(lx, 0); lost.append(lx); searches[-1]["lost"] = lx
                unpinned += max(0, gap)
                damaged.append(i); i += 1
                continue
            status = "NOT_FOUND"; break
        unpinned += max(0, gap)
        if len(searches) > 5000:
            status = "TOO_MANY_PIECES"; break
    good_bytes = frames[i][0] if status != "PROVEN" and i < len(frames) else mpos
    nclus = -(-mpos // CS)
    used = [P.cluster_of(j) for j in range(L, nclus)] if status == "PROVEN" else []
    real = [c for c in used if c]
    row.update(frames=len(frames), frames_good=i if status != "PROVEN" else len(frames), good_until=good_bytes,
               searches=len(searches), head_scans=head_scans, jumps=P.jumps, unpinned_clusters=unpinned,
               clusters_in_use=sum(allocated(c) for c in real), search_log=searches[:60],
               duplicate_clusters=len(real) - len(set(real)), missing_clusters=sum(1 for c in used if c is None),
               lost_clusters=len(lost))
    if status == "PROVEN" and (row["clusters_in_use"] or row["duplicate_clusters"] or row["missing_clusters"]):
        status = "PROVEN_BUT_CLUSTERS_SHARED"
    if status == "PROVEN" and lost:
        status = "PROVEN_EXCEPT_LOST_CLUSTERS"
        # every frame with bytes in a lost cluster is damaged (also one whose check passed: a long NAL unit can run
        # right across a cluster without a header in it); when do they play?  (decode time of each damaged sample)
        for x in lost:
            a_, b2 = x * CS, (x + 1) * CS
            damaged.extend(fi for fi, f in enumerate(frames) if f[0] < b2 and f[0] + f[1] > a_)
        dts = {}
        spans_t = []
        for fi in sorted(set(damaged)):
            ti, sidx = frames[fi][3], frames[fi][4]
            if ti not in dts:
                acc = 0; arr = []
                for d_ in trs[ti].durations():
                    arr.append(acc); acc += d_
                dts[ti] = arr
            t_ = dts[ti][sidx] / trs[ti].timescale
            if spans_t and t_ - spans_t[-1][1] < 1.0:
                spans_t[-1][1] = t_
            else:
                spans_t.append([t_, t_])
        row.update(damaged_frames=len(set(damaged)), damaged_seconds=[[round(a, 2), round(b_, 2)] for a, b_ in spans_t],
                   lost_file_clusters=lost[:200])
    row["verdict"] = status
    if status in ("PROVEN", "PROVEN_EXCEPT_LOST_CLUSTERS") and A.apply:
        root = OUT if unpinned == 0 and status == "PROVEN" else REVR
        dest = os.path.join(root, dst)
        if os.path.lexists(dest):
            row["note"] = "a file exists there already"
        elif shutil.disk_usage(root).free < P.size + A.reserve_gb * 1e9:
            row["note"] = "not enough free space on the rescue disk"
        else:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = dest + ".partial"; hsh = hashlib.sha256(); pos = 0
            with open(tmp, "wb") as o_:
                while pos < P.size:
                    b = P.read(pos, min(32 << 20, P.size - pos))
                    if not b:
                        break
                    o_.write(b); hsh.update(b); pos += len(b)
                o_.flush(); os.fsync(o_.fileno())
            if pos != P.size:
                row["note"] = "short read at %d" % pos
            else:
                st = os.stat(mfile)
                os.rename(tmp, dest)
                set_times(dest, st.st_mtime, getattr(st, "st_birthtime", 0))
                row.update(written=True, sha256=hsh.hexdigest(), dest=os.path.relpath(dest, root), review=root == REVR)
    finish(row["verdict"])
print("TOTAL", json.dumps(TOT))
