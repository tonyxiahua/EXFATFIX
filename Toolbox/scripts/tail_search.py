#!/usr/bin/python3
"""
tail_search.py - complete a cut MP4/MOV whose index (moov) survived, when its missing rest lies on the source disk in
pieces (it was written at the same time as other files, so its clusters are interleaved with theirs).  Read-only on the
source; writes only with --apply, to OUT_ROOT/<mirror path> (or to REVIEW_ROOT when some clusters could not be pinned).

  tail_search.py DEVICE DUALWALK_DIR TARGETS.tsv COPY_MANIFEST MIRROR_ROOT OUT_ROOT REVIEW_ROOT LOG.jsonl
                 [--apply] [--window 8192] [--reserve-gb 150]

TARGETS.tsv: path, first (first cluster), nofat (1/0), live (bytes surviving), file_bytes (from the index).

How the missing clusters are placed, one after the other:
  * proposal: the next cluster on the disk, except that a cluster in use now or carrying an old link or end mark of
    some chain is passed over (another file's), and where the previous cluster still has its own old link it is followed;
  * every video frame the index places in the missing part is checked where the proposal puts it: H.264/HEVC frames
    must be NAL units chaining exactly to the frame end with valid headers, ProRes frames start with their size and
    'icpf', R3D NE frames are an 'NRAW' box of exactly their size;
  * when a frame fails, the NAL unit (or frame start) where it fails names the first wrong cluster; free clusters
    after (then before) the last good one are searched for the one that makes this frame AND the next two frames
    check out exactly; the placement continues from there.
Clusters between the last checked point and a jump that hold no frame or NAL start cannot be pinned by the index: when
there are any, the file is written to REVIEW_ROOT instead of OUT_ROOT and the log names them.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, mmap, json, time, hashlib, argparse, csv, unicodedata, shutil, bisect
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

ap = argparse.ArgumentParser()
for x in ("device", "dualwalk", "targets", "manifest", "mirror", "out", "review", "log"):
    ap.add_argument(x)
ap.add_argument("--apply", action="store_true")
ap.add_argument("--window", type=int, default=8192)
ap.add_argument("--reserve-gb", type=float, default=150)
A = ap.parse_args()
OUT = os.path.realpath(A.out); MIR = os.path.realpath(A.mirror); REV = os.path.realpath(A.review)
for p in (OUT, MIR, REV, os.path.realpath(A.log)):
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
NALK = ("hvc1", "hev1", "avc1", "avc3")
PRORES = ("apch", "apcn", "apcs", "apco", "ap4h", "ap4x")


def norm(path):
    return unicodedata.normalize("NFC", "/".join(c.translate(SFM).rstrip(" .") for c in path.split("/")))


def allocated(c):
    i = c - 2
    return (BM[i >> 3] >> (i & 7)) & 1


def foreign(c):
    return allocated(c) or FAT[c] != 0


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


class Placement:
    """file cluster j (>= L) -> disk cluster; the surviving part comes from the mirror file"""

    def __init__(self, mirror_file, live, last):
        self.m = open(mirror_file, "rb"); self.live = live; self.L = live // CS; self.last = last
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

    def cluster_of(self, j):
        k = j - self.L
        while len(self.cl) <= k:
            if self.cl:
                nx = self.propose_next(self.cl[-1])
            else:
                nx = self.propose_next(self.last, first=True)
            if nx >= NF:
                return None
            if self.cl and nx != self.cl[-1] + 1:
                self.jumps += 1
            self.cl.append(nx)
        return self.cl[k]

    def pin(self, j, c):
        """file cluster j is at disk cluster c; everything after j is proposed afresh"""
        k = j - self.L
        del self.cl[k:]
        if self.cl and c != self.cl[-1] + 1:
            self.jumps += 1
        self.cl.append(c)

    def block(self, c):
        b = self.cache.get(c)
        if b is None:
            if len(self.cache) > 1024:
                self.cache.clear()
            b = os.pread(fd, CS, heap + (c - 2) * CS)
            self.cache[c] = b
        return b

    def read(self, off, n, override=None):
        """override: {file cluster: disk cluster} tried without changing the placement"""
        out = []
        if off < self.live:
            k = min(n, self.live - off); self.m.seek(off); out.append(self.m.read(k)); off += k; n -= k
        while n > 0:
            j = off // CS
            c = override.get(j) if override and j in override else self.cluster_of(j)
            if c is None:
                break
            blk = self.block(c); a = off - j * CS; b = blk[a:a + min(n, CS - a)]
            if not b:
                break
            out.append(b); off += len(b); n -= len(b)
        return b"".join(out)


def check_nal(b, hevc):
    """(None, -) if the NAL units chain exactly to the end with valid headers, else (offset of the first bad unit,
    offset of the last good unit before it or None)"""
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
    """(None, -) = good; else (offset inside the frame where it is wrong, offset of the last good unit or None)"""
    if len(b) < size:
        return len(b), None
    if kind in NALK:
        return check_nal(b, kind.startswith("hv"))
    if kind in PRORES:
        return (None, None) if (b[4:8] == b"icpf" and int.from_bytes(b[:4], "big") <= size) else (0, None)
    if kind == "NR3D":
        return (None, None) if (int.from_bytes(b[:4], "big") == size and b[4:8] == b"NRAW"
                                and b[8:16] == b"\x00\x00\x00\x0cNRFM" and b[24:28] == b"NRFH") else (0, None)
    return None, None


def head_ok(kind, blk, o, remaining):
    """quick test of one candidate cluster: does a frame / NAL unit start at offset o of it?"""
    if kind in NALK:
        if o + 6 > len(blk):
            return True
        ln = int.from_bytes(blk[o:o + 4], "big"); b0, b1 = blk[o + 4], blk[o + 5]
        if ln < 2 or ln + 4 > remaining or b0 & 0x80:
            return False
        if kind.startswith("hv") and ((b0 & 1) or (b1 >> 3) or (b1 & 7) == 0):
            return False
        return True
    if kind in PRORES:
        return o + 8 > len(blk) or blk[o + 4:o + 8] == b"icpf"
    if kind == "NR3D":
        return o + 8 > len(blk) or blk[o + 4:o + 8] == b"NRAW"
    return True


# ---------------------------------------------------------------------------------------------------- inputs
targets = list(csv.DictReader(open(A.targets, encoding="utf-8", errors="surrogateescape"), delimiter="\t"))
want = {norm(t["path"]) for t in targets}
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

TOT = {}
for t in sorted(targets, key=lambda t: int(t["file_bytes"])):
    path = t["path"]; t0 = time.time()
    if path in done:
        continue
    dst = dst_of.get(norm(path), path); mfile = os.path.join(MIR, dst)
    live = int(t["live"]); fsize = int(t["file_bytes"])
    row = dict(path=path, dst=dst, live=live, file_bytes=fsize)
    if not os.path.isfile(mfile) or os.path.getsize(mfile) != live or live % CS:
        row["verdict"] = "NO_USABLE_MIRROR_FILE"; write_log(row); print(json.dumps(row, ensure_ascii=False)); continue
    last, seen = live_last(int(t["first"]), live, t["nofat"] == "1")
    if seen != live // CS:
        row["verdict"] = "LIVE_CHAIN_BROKEN"; write_log(row); print(json.dumps(row, ensure_ascii=False)); continue
    moov, mpos = mp4lib.read_moov(mfile)
    trs = mp4lib.tracks(moov)
    frames = []                                   # (offset, size, kind) of the checkable frames in the missing part
    for off, ti, si, n, nb in mp4lib.file_chunks(trs):
        tr = trs[ti]
        if not (tr.fourcc in NALK or tr.fourcc in PRORES or tr.fourcc == "NR3D"):
            continue
        p = off
        for k in range(n):
            ss = tr.sample_size(si + k)
            if p + ss > live:
                frames.append((p, ss, tr.fourcc))
            p += ss
    frames.sort()
    if not frames or frames[-1][0] + frames[-1][1] > fsize:
        row["verdict"] = "INDEX_DOES_NOT_FIT"; write_log(row); print(json.dumps(row, ensure_ascii=False)); continue
    P = Placement(mfile, live, last)
    searches = []; unpinned = 0; verified_j = P.L - 1; status = "PROVEN"; i = 0
    while i < len(frames):
        off, ss, kind = frames[i]
        b = P.read(off, ss)
        bad, prev_ok = check(kind, b, ss)
        if bad is None:
            verified_j = max(verified_j, (off + ss - 1) // CS); i += 1
            continue
        q = off + bad; X = q // CS                 # the first cluster known to be wrong
        if X < P.L:
            status = "BAD_FRAME_IN_SURVIVING_PART"; break
        if searches and searches[-1]["file_cluster"] == X and searches[-1]["at"] == q:
            status = "LOOP"; break
        checked_j = max(verified_j, (off + prev_ok) // CS if prev_ok is not None else verified_j)
        used_set = set(P.cl[:X - P.L])
        # search: which free cluster makes frame i (from q) and the next two frames check out?
        prev_disk = P.cluster_of(X - 1) if X - 1 >= P.L else P.last
        o = q - X * CS; found = None; tested = 0
        spans = [(prev_disk + 1, prev_disk + 1 + A.window), (max(2, prev_disk - A.window), prev_disk)]
        for lo, hi in spans:
            c = lo
            while c < hi and found is None:
                nblk = min(64, hi - c)
                data = os.pread(fd, nblk * CS, heap + (c - 2) * CS)
                for k in range(nblk):
                    cc = c + k
                    blk = data[k * CS:(k + 1) * CS]
                    if not head_ok(kind, blk, o, off + ss - q):
                        continue
                    if allocated(cc) or cc in used_set:
                        continue
                    P.cache[cc] = blk; tested += 1
                    # full test: place X at cc and propose onward from there, without committing
                    save = list(P.cl); save_j = P.jumps; P.pin(X, cc)
                    good = check(kind, P.read(off, ss), ss)[0] is None
                    for f2 in frames[i + 1:i + 3]:
                        if not good:
                            break
                        good = check(f2[2], P.read(f2[0], f2[1]), f2[1])[0] is None
                    if good:
                        found = cc; break
                    P.cl = save; P.jumps = save_j
                c += nblk
            if found is not None:
                break
        gap = X - 1 - checked_j                    # clusters between the last checked point and X: not pinned
        searches.append(dict(file_cluster=X, at=q, found=found, tested=tested, unpinned_before=max(0, gap)))
        if found is None:
            status = "NOT_FOUND"; break
        unpinned += max(0, gap)
        if len(searches) > 5000:
            status = "TOO_MANY_PIECES"; break
    good_bytes = frames[i][0] if status != "PROVEN" and i < len(frames) else fsize
    used = [P.cluster_of(j) for j in range(P.L, -(-fsize // CS))] if status == "PROVEN" else []
    row.update(verdict=status, frames=len(frames), frames_good=i if status != "PROVEN" else len(frames),
               good_until=good_bytes, searches=len(searches), jumps=P.jumps, unpinned_clusters=unpinned,
               clusters_in_use=sum(allocated(c) for c in used if c), search_log=searches[:40],
               duplicate_clusters=len(used) - len(set(used)))
    if status == "PROVEN" and (row["clusters_in_use"] or row["duplicate_clusters"]):
        row["verdict"] = "PROVEN_BUT_CLUSTERS_SHARED"
    if row["verdict"] == "PROVEN" and A.apply:
        root = OUT if unpinned == 0 else REV
        dest = os.path.join(root, dst)
        if os.path.lexists(dest):
            row["note"] = "a file exists there already"
        elif shutil.disk_usage(root).free < fsize + A.reserve_gb * 1e9:
            row["note"] = "not enough free space on the rescue disk"
        else:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = dest + ".partial"; hsh = hashlib.sha256(); pos = 0
            with open(tmp, "wb") as o_:
                while pos < fsize:
                    b = P.read(pos, min(32 << 20, fsize - pos))
                    if not b:
                        break
                    o_.write(b); hsh.update(b); pos += len(b)
                o_.flush(); os.fsync(o_.fileno())
            if pos != fsize:
                row["note"] = "short read at %d" % pos
            else:
                st = os.stat(mfile)
                os.rename(tmp, dest)
                set_times(dest, st.st_mtime, getattr(st, "st_birthtime", 0))
                row.update(written=True, sha256=hsh.hexdigest(), dest=os.path.relpath(dest, root),
                           review=root == REV)
    row["took_s"] = round(time.time() - t0, 1)
    write_log(row)
    TOT[row["verdict"]] = TOT.get(row["verdict"], 0) + 1
    print(json.dumps({k: v for k, v in row.items() if k != "search_log"}, ensure_ascii=False), flush=True)
print("TOTAL", json.dumps(TOT))
