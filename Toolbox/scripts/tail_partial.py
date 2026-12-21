#!/usr/bin/python3
"""
tail_partial.py - for a cut video whose index survived but whose missing part tail_search.py could follow only up to
a point (its verdict NOT_FOUND), write everything up to that point as a file of its own with a shortened index (the
surviving part plus the frames tail_search proved), so that it plays on its own.
Read-only on the source; writes only OUT_ROOT/<mirror path> (an earlier file there is first moved to SUPERSEDED_ROOT,
never deleted) and one JSON line per file to LOG.

  tail_partial.py DEVICE DUALWALK_DIR TARGETS.tsv COPY_MANIFEST MIRROR_ROOT OUT_ROOT SUPERSEDED_ROOT LOG.jsonl
                  SEARCH_LOG.jsonl PATH... [--reserve-gb 150]

The placement of the missing clusters is redone exactly as tail_search.py does it (same rules, same disk snapshot) and
must stop at the same frame as SEARCH_LOG says (frames_good, good_until), else nothing is written.  The file is cut at
the start of the first frame that could not be found, its index shortened with trim_index.trim (whole frames only),
and every kept frame checked again in the written file (RED: frame headers; other codecs: decoded whole by ffmpeg).
Where the search had to look for the continuation, the frame just before that place is listed as "suspect": its
start checked out, but the clusters between its first cluster and the place found are not pinned by anything; the
time of each is given.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, mmap, json, time, argparse, csv, unicodedata, shutil, subprocess, importlib.util

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import mp4lib
_spec = importlib.util.spec_from_file_location("trim_index", os.path.join(TOOLS, "trim_index.py"))
TI = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(TI)

ap = argparse.ArgumentParser()
for x in ("device", "dualwalk", "targets", "manifest", "mirror", "out", "superseded", "log", "search_log"):
    ap.add_argument(x)
ap.add_argument("paths", nargs="+")
ap.add_argument("--window", type=int, default=8192)
ap.add_argument("--reserve-gb", type=float, default=150)
A = ap.parse_args()
OUT = os.path.realpath(A.out); MIR = os.path.realpath(A.mirror); SUP = os.path.realpath(A.superseded)
for p in (OUT, MIR, SUP, os.path.realpath(A.log)):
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


# ------------------------------------------------- the same placement rules as tail_search.py (copied unchanged)
def allocated(c):
    i = c - 2
    return (BM[i >> 3] >> (i & 7)) & 1


def foreign(c):
    return allocated(c) or FAT[c] != 0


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
        return (None, None) if (b[4:8] == b"icpf" and int.from_bytes(b[:4], "big") <= size) else (0, None)
    if kind == "NR3D":
        return (None, None) if (int.from_bytes(b[:4], "big") == size and b[4:8] == b"NRAW"
                                and b[8:16] == b"\x00\x00\x00\x0cNRFM" and b[24:28] == b"NRFH") else (0, None)
    return None, None


def head_ok(kind, blk, o, remaining):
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


def write_log(row):
    with open(A.log, "a", encoding="utf-8", errors="surrogateescape") as lf:
        lf.write(json.dumps(row, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------------------------------- inputs
targets = {norm(t["path"]): t for t in csv.DictReader(open(A.targets, encoding="utf-8", errors="surrogateescape"),
                                                       delimiter="\t")}
found_before = {}
for line in open(A.search_log, encoding="utf-8", errors="surrogateescape"):
    try:
        d = json.loads(line)
    except ValueError:
        continue
    found_before[norm(d["path"])] = d                        # the newest line per file counts
dst_of = {}
with open(A.manifest, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    iP, iD = h.index("relpath"), h.index("dst_relpath")
    want = {norm(p) for p in A.paths}
    for line in f:
        p = line.rstrip("\n").split("\t")
        k = norm(p[iP])
        if k in want:
            dst_of[k] = p[iD] or p[iP]

for path in A.paths:
    t0 = time.time(); k = norm(path); row = dict(path=path)
    try:
        t = targets.get(k); prev = found_before.get(k)
        if not t or not prev:
            raise TI.Fail("not in the targets or in the search log")
        if prev.get("verdict") != "NOT_FOUND":
            raise TI.Fail("search log verdict is %s, not NOT_FOUND" % prev.get("verdict"))
        dst = dst_of.get(k, path); mfile = os.path.join(MIR, dst)
        live = int(t["live"]); fsize = int(t["file_bytes"])
        if not os.path.isfile(mfile) or os.path.getsize(mfile) != live or live % CS:
            raise TI.Fail("no usable mirror file")
        last, seen = live_last(int(t["first"]), live, t["nofat"] == "1")
        if seen != live // CS:
            raise TI.Fail("live chain broken")
        moov, mpos = mp4lib.read_moov(mfile)
        trs = mp4lib.tracks(moov)
        frames = []                       # (offset, size, kind, sample number) of the checkable frames in the missing part
        for off, ti, si, n, nb in mp4lib.file_chunks(trs):
            tr = trs[ti]
            if not (tr.fourcc in NALK or tr.fourcc in PRORES or tr.fourcc == "NR3D"):
                continue
            p = off
            for q in range(n):
                ss = tr.sample_size(si + q)
                if p + ss > live:
                    frames.append((p, ss, tr.fourcc, si + q))
                p += ss
        frames.sort()
        P = Placement(mfile, live, last)
        searches = []; verified_j = P.L - 1; status = "PROVEN"; i = 0
        while i < len(frames):
            off, ss, kind, _ = frames[i]
            b = P.read(off, ss)
            bad, prev_ok = check(kind, b, ss)
            if bad is None:
                verified_j = max(verified_j, (off + ss - 1) // CS); i += 1
                continue
            q = off + bad; X = q // CS
            if X < P.L:
                status = "BAD_FRAME_IN_SURVIVING_PART"; break
            if searches and searches[-1]["file_cluster"] == X and searches[-1]["at"] == q:
                status = "LOOP"; break
            checked_j = max(verified_j, (off + prev_ok) // CS if prev_ok is not None else verified_j)
            used_set = set(P.cl[:X - P.L])
            prev_disk = P.cluster_of(X - 1) if X - 1 >= P.L else P.last
            proposed = P.cluster_of(X)
            o = q - X * CS; found = None; tested = 0
            spans = [(prev_disk + 1, prev_disk + 1 + A.window), (max(2, prev_disk - A.window), prev_disk)]
            for lo, hi in spans:
                c = lo
                while c < hi and found is None:
                    nblk = min(64, hi - c)
                    data = os.pread(fd, nblk * CS, heap + (c - 2) * CS)
                    for kk in range(nblk):
                        cc = c + kk
                        blk = data[kk * CS:(kk + 1) * CS]
                        if not head_ok(kind, blk, o, off + ss - q):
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
                            found = cc; break
                        P.cl = save; P.jumps = save_j
                    c += nblk
                if found is not None:
                    break
            searches.append(dict(file_cluster=X, at=q, found=found, frame=i, proposed=proposed, before=prev_disk,
                                 pinned_from=(off + prev_ok) if prev_ok is not None else (frames[i - 1][0] if i else live),
                                 unpinned_before=max(0, X - 1 - checked_j)))
            if found is None:
                status = "NOT_FOUND"; break
            if len(searches) > 5000:
                status = "TOO_MANY_PIECES"; break
        good_until = frames[i][0] if status != "PROVEN" and i < len(frames) else fsize
        row.update(redo_verdict=status, frames_good=i, good_until=good_until, searches=len(searches))
        if status != "NOT_FOUND" or i != prev.get("frames_good") or good_until != prev.get("good_until"):
            raise TI.Fail("the placement did not stop where the search log says (%s, %s, %s)"
                          % (status, i, good_until))
        if good_until <= live:
            raise TI.Fail("nothing found beyond the surviving part")
        # before each place that had to be searched for: the clusters between the last checked point and that place
        # are pinned by nothing, unless the cluster put just before it is the disk cluster just before the one found
        # (then the file ran on without a jump up to there).  The frames lying in such clusters are "suspect".
        suspect = []
        for s in searches[:-1]:
            a = s["pinned_from"] // CS; X = s["file_cluster"]
            if X - 1 <= a or s["before"] == s["found"] - 1:
                continue
            lo, hi = (a + 1) * CS, X * CS
            fi = min(s["frame"], len(frames) - 1)
            while fi >= 0 and frames[fi][0] + frames[fi][1] > lo:
                f = frames[fi]
                if f[0] < hi:
                    suspect.append(dict(sample=f[3], file_clusters=[a + 1, X - 1]))
                fi -= 1
        dest = os.path.join(OUT, dst)
        if shutil.disk_usage(OUT).free < good_until + A.reserve_gb * 1e9:
            raise TI.Fail("not enough free space on the rescue disk")
        tmp, info = TI.trim(mfile, dest, size=good_until, pread=lambda n, off: P.read(off, n))
        row.update(info)
        nr = TI.nr3d(tmp)
        if nr is not None:
            bad, n = nr
            row.update(frames_checked=n, frames_bad=bad, check="RED frame headers (no RED decoder here)")
            if bad or not n:
                raise TI.Fail("RED frame headers wrong; left at " + tmp)
        else:
            r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", tmp, "-f", "null", "-"],
                               capture_output=True, text=True)
            errs = [l for l in r.stderr.split("\n") if l.strip()]
            row.update(decode_errors=len(errs), first_errors=errs[:3], check="decoded whole by ffmpeg")
            if errs:
                raise TI.Fail("decoding errors; left at " + tmp)
        spf = info["seconds"] / info["video_frames_kept"]
        for s in suspect:
            s["second"] = round(s["sample"] * spf, 2)
        row.update(suspect_frames=suspect)
        if os.path.lexists(dest):
            old = os.path.join(SUP, os.path.relpath(dest, os.path.dirname(OUT)))
            if os.path.lexists(old):
                raise TI.Fail("an earlier file is in the way at " + old + "; left at " + tmp)
            os.makedirs(os.path.dirname(old), exist_ok=True)
            os.rename(dest, old); row["earlier_file_moved_to"] = old
        os.rename(tmp, dest)
        st = os.stat(mfile); os.utime(dest, (st.st_mtime, st.st_mtime))
        row.update(result="playable", dest=dest)
    except TI.Fail as e:
        row.update(result="failed", why=str(e))
    row["took_s"] = round(time.time() - t0, 1)
    write_log(row)
    print(json.dumps(row, ensure_ascii=False), flush=True)
