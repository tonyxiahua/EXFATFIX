#!/usr/bin/python3
"""
end_complete.py - complete cut MP4/MOV files whose index (moov) was at the END, using the orphan moov that
moov_match.py proved to belong to the file, and the old FAT chain followed backward from that moov.
Read-only on the source device; writes only with --apply, to OUT_ROOT/<mirror path>.

  end_complete.py DEVICE DUALWALK_DIR MOOV_MATCH.tsv COPY_MANIFEST MIRROR_ROOT OUT_ROOT LOG.jsonl
                  [--apply] [--only PATH] [--reserve-gb 150]

For a file:
  * the moov's cluster M is file cluster Jm (= where the mdat ends); the old FAT links are followed backward from M,
    one cluster at a time, using a link only when exactly ONE free cluster points to the current one; the walk must
    reach the cut (file cluster L) - otherwise the file is left alone (CHAIN_DOES_NOT_REACH_CUT);
  * every video frame the moov places in the missing part (and the one across the cut) is checked whole where the
    chain puts it: H.264/HEVC frames must be NAL units chaining exactly to the frame end with valid headers; ProRes
    frames are checked down to every slice header (slices are a few KB, so every cluster of a frame is tested);
    R3D NE frames must be an 'NRAW' box of exactly the frame size;
  * none of the chain's clusters may be in use now, and none may appear twice.
Only then (with --apply) is the file written: the surviving part from the mirror, the chain's clusters, then the moov
bytes as read and parsed.  .partial first, renamed when complete; times copied from the mirror file.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, mmap, json, time, hashlib, argparse, csv, unicodedata, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib, prores_check

ap = argparse.ArgumentParser()
for x in ("device", "dualwalk", "matches", "manifest", "mirror", "out", "log"):
    ap.add_argument(x)
ap.add_argument("--apply", action="store_true")
ap.add_argument("--only", action="append", default=[])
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


def norm(path):
    return unicodedata.normalize("NFC", "/".join(c.translate(SFM).rstrip(" .") for c in path.split("/")))


def allocated(c):
    i = c - 2
    return (BM[i >> 3] >> (i & 7)) & 1


REV = None


def preds(c):
    """FREE clusters whose (old) FAT entry points to c (a reverse index of the jumping links is built once)"""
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
    """old FAT links followed backward from M, a link used only when exactly one free cluster points to the current"""
    seq = [M]; c = M; why = "all steps"
    for _ in range(steps):
        ps = preds(c)
        if len(ps) != 1:
            why = "no free predecessor" if not ps else "%d predecessors" % len(ps)
            break
        c = ps[0]; seq.append(c)
    seq.reverse()
    return seq, why


def check_nal(b, hevc):
    p = 0; end = len(b)
    while p < end:
        if p + 6 > end:
            return p
        ln = int.from_bytes(b[p:p + 4], "big")
        if ln < 2 or p + 4 + ln > end:
            return p
        b0, b1 = b[p + 4], b[p + 5]
        if b0 & 0x80 or (hevc and ((b0 & 1) or (b1 >> 3) or (b1 & 7) == 0)):
            return p
        p += 4 + ln
    return None


def frame_bad(kind, b, size):
    if len(b) < size:
        return len(b)
    if kind in NALK:
        return check_nal(b, kind.startswith("hv"))
    if kind in PRORES:
        return prores_check.frame_bad(b, size)
    if kind == "NR3D":
        ok = (int.from_bytes(b[:4], "big") == size and b[4:8] == b"NRAW"
              and b[8:16] == b"\x00\x00\x00\x0cNRFM" and b[24:28] == b"NRFH")
        return None if ok else 0
    return None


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


class Layout:
    """file bytes: [0, live) from the mirror; file cluster j in [L, Jm] from disk cluster cl[j - L]; from mpos on,
    the moov bytes as read"""

    def __init__(self, mfile, live, cl, mpos, moov):
        self.m = open(mfile, "rb"); self.live = live; self.L = live // CS; self.cl = cl
        self.mpos = mpos; self.moov = moov; self.size = mpos + len(moov); self.cache = {}

    def block(self, j):
        b = self.cache.get(j)
        if b is None:
            if len(self.cache) > 512:
                self.cache.clear()
            k0 = j - self.L; c0 = self.cl[k0]; n = 1
            while n < 64 and k0 + n < len(self.cl) and self.cl[k0 + n] == c0 + n:
                n += 1
            data = os.pread(fd, n * CS, heap + (c0 - 2) * CS)
            for i in range(n):
                self.cache[j + i] = data[i * CS:(i + 1) * CS]
            b = self.cache[j]
        return b

    def read(self, off, n):
        out = []
        n = min(n, self.size - off)
        if off < self.live and n > 0:
            k = min(n, self.live - off); self.m.seek(off); out.append(self.m.read(k)); off += k; n -= k
        while n > 0 and off < self.mpos:
            j = off // CS
            blk = self.block(j); a = off - j * CS; k = min(n, CS - a, self.mpos - off)
            out.append(blk[a:a + k]); off += k; n -= k
        if n > 0:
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

TOT = {}
for r in sorted(rows, key=lambda r: int(r["mpos"])):
    path = r["path"]; k = norm(path); t0 = time.time()
    if k in done:
        continue
    row = dict(path=path, moov_cluster=int(r["moov_cluster"]), moov_size=int(r["moov_size"]))

    def finish(verdict, **kw):
        row.update(verdict=verdict, took_s=round(time.time() - t0, 1), **kw)
        write_log(row); TOT[verdict] = TOT.get(verdict, 0) + 1
        print(json.dumps(row, ensure_ascii=False), flush=True)
    dst = dst_of.get(k, path); mfile = os.path.join(MIR, dst)
    live = os.path.getsize(mfile) if os.path.isfile(mfile) else -1
    if live <= 0 or live % CS:
        finish("NO_USABLE_MIRROR_FILE"); continue
    L = live // CS; M = int(r["moov_cluster"]); msize = int(r["moov_size"]); mpos = int(r["mpos"])
    o = mpos % CS; Jm = mpos // CS
    raw = os.pread(fd, -(-(o + msize) // CS) * CS, heap + (M - 2) * CS); moov = raw[o:o + msize]
    if moov[4:8] != b"moov" or struct.unpack_from(">I", moov, 0)[0] != msize:
        finish("MOOV_CHANGED"); continue
    trs = mp4lib.tracks(moov)
    seq, why = chain_back(M, Jm - L)
    if len(seq) < Jm - L + 1:
        finish("CHAIN_DOES_NOT_REACH_CUT", chain_from=(Jm - len(seq) + 1) * CS, chain_stop=why, live=live, mpos=mpos)
        continue
    cl = seq                                              # file clusters L .. Jm
    fo = first_of.get(k)
    lay = Layout(mfile, live, cl, mpos, moov)
    in_use = sum(allocated(c) for c in cl); dups = len(cl) - len(set(cl))
    # every frame from the one across the cut on
    frames = []
    for off, ti, si, n, nb in mp4lib.file_chunks(trs):
        tr = trs[ti]
        if not (tr.fourcc in NALK or tr.fourcc in PRORES or tr.fourcc == "NR3D"):
            continue
        p = off
        for q in range(n):
            ss = tr.sample_size(si + q)
            if p + ss > live:
                frames.append((p, ss, tr.fourcc))
            p += ss
    frames.sort()
    covered = set(); bad_at = None; nchk = 0
    for p, ss, kind in frames:
        b = lay.read(p, ss); nchk += 1
        r_ = frame_bad(kind, b, ss)
        if r_ is not None:
            bad_at = p + r_; break
        for j in range(max(L, p // CS), min(Jm, (p + ss - 1) // CS) + 1):
            covered.add(j)
    row.update(live=live, mpos=mpos, file_bytes=lay.size, chain_clusters=len(cl), chain_jumps=sum(
        1 for i in range(1, len(cl)) if cl[i] != cl[i - 1] + 1), chain_first=cl[0], preds_of_chain_first=preds(cl[0]),
        frames=len(frames), frames_checked=nchk, clusters_in_use=in_use, duplicate_clusters=dups,
        clusters_without_frame=(Jm - L + 1) - len(covered), codec=",".join(t.fourcc for t in trs))
    if bad_at is not None:
        finish("WRONG_DATA", bad_at=bad_at, good_frames=nchk - 1); continue
    if in_use or dups:
        finish("PROVEN_BUT_CLUSTERS_SHARED"); continue
    row["verdict"] = "PROVEN"
    if A.apply:
        dest = os.path.join(OUT, dst)
        if os.path.lexists(dest):
            row["note"] = "a file exists there already"
        elif shutil.disk_usage(OUT).free < lay.size + A.reserve_gb * 1e9:
            row["note"] = "not enough free space on the rescue disk"
        else:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = dest + ".partial"; hsh = hashlib.sha256(); pos = 0
            with open(tmp, "wb") as o_:
                while pos < lay.size:
                    b = lay.read(pos, min(32 << 20, lay.size - pos))
                    if not b:
                        break
                    o_.write(b); hsh.update(b); pos += len(b)
                o_.flush(); os.fsync(o_.fileno())
            if pos != lay.size:
                row["note"] = "short read at %d" % pos
            else:
                st = os.stat(mfile)
                os.rename(tmp, dest)
                set_times(dest, st.st_mtime, getattr(st, "st_birthtime", 0))
                row.update(written=True, sha256=hsh.hexdigest(), dest=os.path.relpath(dest, OUT))
    finish(row["verdict"])
print("TOTAL", json.dumps(TOT))
