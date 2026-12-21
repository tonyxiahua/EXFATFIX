#!/usr/bin/python3
"""
moov_match.py - for cut MP4/MOV files whose index (moov) was at the END of the file (so the surviving part has none),
find that index among the orphan moov boxes the carver found in free space, and prove it belongs to the file.
Read-only everywhere (the source device is only read); writes only its report.

  moov_match.py DEVICE DUALWALK_DIR CUT_CHECK.tsv CARVE_MOOV.tsv COPY_MANIFEST MIRROR_ROOT PATHS.txt OUT.tsv LOG.jsonl

A candidate MATCHES only if
  * it sits at the in-cluster offset where the file's mdat ends (files start on a cluster boundary),
  * it parses as a moov whose samples end exactly where the file's mdat ends, and start right after the mdat header,
  * every video frame it places inside the surviving part checks out there (H.264/HEVC: NAL units chaining exactly
    to the frame end with valid headers; ProRes: size + 'icpf'; R3D NE: 'NRAW' box of exactly the frame size).
Then two looks at where the missing middle may lie:
  back_good_from      if the file lay contiguous on the disk just before its moov: from which file offset on do all
                      tested frames check out there (binary search, then 64 random frames and 20 at the border)
  forward_good_until  going forward from the cut, passing over other files' clusters: how far the frames check out
  chain_back_*        following the old FAT links backward from the moov's cluster (chkdsk freed the chain without
                      always zeroing it): where the walk stops, whether it joins the surviving part, and how many of
                      up to 300 frames in the part it covers check out there
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, mmap, json, time, argparse, csv, unicodedata, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

ap = argparse.ArgumentParser()
for x in ("device", "dualwalk", "check", "moovs", "manifest", "mirror", "paths", "out_tsv", "log"):
    ap.add_argument(x)
A = ap.parse_args()
for p in (A.out_tsv, A.log):
    rp = os.path.realpath(p)
    if RP.on_source(rp):
        sys.exit("refusing: %s is on the source volume" % rp)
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


def foreign(c):
    return allocated(c) or FAT[c] != 0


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


def frame_ok(kind, b, size):
    """b: the first need_bytes(kind, size) bytes of a frame of the given size (the whole frame for H.264/HEVC)"""
    if len(b) < need_bytes(kind, size):
        return False
    if kind in NALK:
        return check_nal(b, kind.startswith("hv")) is None
    if kind in PRORES:
        return b[4:8] == b"icpf" and int.from_bytes(b[:4], "big") <= size
    if kind == "NR3D":
        return (int.from_bytes(b[:4], "big") == size and b[4:8] == b"NRAW"
                and b[8:16] == b"\x00\x00\x00\x0cNRFM" and b[24:28] == b"NRFH")
    return True


def need_bytes(kind, size):
    """how much of a frame must be read to check it"""
    if kind in PRORES:
        return min(size, 8)
    if kind == "NR3D":
        return min(size, 28)
    return size


CACHE = {}


def block(c):
    b = CACHE.get(c)
    if b is None:
        if len(CACHE) > 2048:
            CACHE.clear()
        b = os.pread(fd, CS, heap + (c - 2) * CS)
        CACHE[c] = b
    return b


def read_mapped(off, n, f, mirror=None, live=0):
    """n bytes at file offset off; file cluster j comes from disk cluster f(j) (or, below live, from the mirror)"""
    out = []
    if mirror is not None and off < live:
        k = min(n, live - off); mirror.seek(off); out.append(mirror.read(k)); off += k; n -= k
    while n > 0:
        j = off // CS; c = f(j)
        if c is None or c < 2 or c >= NF:
            break
        blk = block(c); a = off - j * CS; b = blk[a:a + min(n, CS - a)]
        if not b:
            break
        out.append(b); off += len(b); n -= len(b)
    return b"".join(out)


def top_boxes(path):
    """[(type, pos, header_size, size)] of the top-level boxes of a (cut) file, up to and including the mdat"""
    out = []; fsz = os.path.getsize(path)
    with open(path, "rb") as f:
        pos = 0
        while pos + 8 <= fsz:
            f.seek(pos); h = f.read(16)
            size, typ = struct.unpack_from(">I4s", h, 0); hs = 8
            if size == 1:
                size = struct.unpack_from(">Q", h, 8)[0]; hs = 16
            if size < hs:
                break
            out.append((typ, pos, hs, size))
            if typ == b"mdat":
                break
            pos += size
    return out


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
    """follow the old FAT links backward from M for up to `steps` links: (clusters in file order ending with M, why it
    stopped).  A link is used only when exactly one free cluster points to the current one."""
    seq = [M]; c = M; why = "all steps"
    for _ in range(steps):
        ps = preds(c)
        if len(ps) != 1:
            why = "no free predecessor" if not ps else "%d predecessors" % len(ps)
            break
        c = ps[0]; seq.append(c)
    seq.reverse()
    return seq, why


# ---------------------------------------------------------------------------------------------------- inputs
paths = [l.rstrip("\n") for l in open(A.paths, encoding="utf-8", errors="surrogateescape") if l.strip()]
want = {norm(p) for p in paths}
checkrows = {norm(r["path"]): r for r in csv.DictReader(open(A.check, encoding="utf-8", errors="surrogateescape"),
                                                        delimiter="\t") if norm(r["path"]) in want}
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
moovs = {}
for r in csv.DictReader(open(A.moovs), delimiter="\t"):
    moovs.setdefault(int(r["offset"]), []).append((int(r["cluster"]), int(r["moov_size"])))

out = open(A.out_tsv, "w", encoding="utf-8", errors="surrogateescape")
COLS = ["path", "verdict", "moov_cluster", "moov_in_cluster", "moov_size", "mpos", "end_diff", "start_diff",
        "codec", "video_frames", "live_frames_checked", "live_frames_bad", "missing_bytes", "back_good_from",
        "back_note", "back_in_use", "forward_good_until", "fat_next", "fat_preds", "chain_back_from",
        "chain_back_stop", "chain_back_joins", "chain_back_test", "note"]
out.write("\t".join(COLS) + "\n")
logf = open(A.log, "a", encoding="utf-8", errors="surrogateescape")
random.seed(1)

for path in paths:
    k = norm(path); t0 = time.time()
    r = checkrows.get(k); fo = first_of.get(k)
    base = dict(path=path)
    if r is None or fo is None:
        base.update(verdict="NOT_IN_TABLES"); out.write("\t".join(str(base.get(c, "")) for c in COLS) + "\n"); continue
    first, dsize, nofat = fo
    mfile = os.path.join(A.mirror, dst_of.get(k, path))
    live = os.path.getsize(mfile) if os.path.isfile(mfile) else -1
    if live <= 0 or live % CS:
        base.update(verdict="NO_USABLE_MIRROR_FILE"); out.write("\t".join(str(base.get(c, "")) for c in COLS) + "\n"); continue
    L = live // CS
    last, seen = live_last(first, live, nofat)
    boxes = top_boxes(mfile)
    md = [b for b in boxes if b[0] == b"mdat"]
    if not md:
        base.update(verdict="NO_MDAT"); out.write("\t".join(str(base.get(c, "")) for c in COLS) + "\n"); continue
    _, mdpos, mdhs, mdsize = md[0]
    mdat_data = mdpos + mdhs; mpos = mdpos + mdsize
    cands = moovs.get(mpos % CS, [])
    if not cands:
        base.update(verdict="NO_CANDIDATE", mpos=mpos)
        out.write("\t".join(str(base.get(c, "")) for c in COLS) + "\n"); logf.write(json.dumps(base, ensure_ascii=False) + "\n")
        continue
    mirror = open(mfile, "rb")
    for (M, msize) in cands:
        row = dict(base, moov_cluster=M, moov_in_cluster=mpos % CS, moov_size=msize, mpos=mpos,
                   missing_bytes=mpos - live, live=live, first=first, nofat=int(nofat), last=last, L=L)
        o = mpos % CS; ncl = -(-(o + msize) // CS)
        raw = os.pread(fd, ncl * CS, heap + (M - 2) * CS); moov = raw[o:o + msize]
        try:
            if moov[4:8] != b"moov" or struct.unpack_from(">I", moov, 0)[0] != msize:
                raise ValueError("no moov header there")
            trs = mp4lib.tracks(moov)
            chunks = mp4lib.file_chunks(trs)
        except Exception as e:
            row.update(verdict="DOES_NOT_PARSE", note=str(e)[:120])
            out.write("\t".join(str(row.get(c, "")) for c in COLS) + "\n"); logf.write(json.dumps(row, ensure_ascii=False) + "\n")
            continue
        max_end = max(off + nb for off, ti, si, n, nb in chunks); min_off = min(off for off, *_ in chunks)
        row.update(end_diff=mpos - max_end, start_diff=min_off - mdat_data,
                   codec=",".join(t.fourcc for t in trs))
        frames = []
        for off, ti, si, n, nb in chunks:
            tr = trs[ti]
            if not (tr.fourcc in NALK or tr.fourcc in PRORES or tr.fourcc == "NR3D"):
                continue
            p = off
            for q in range(n):
                ss = tr.sample_size(si + q); frames.append((p, ss, tr.fourcc)); p += ss
        frames.sort()
        row["video_frames"] = len(frames)
        if not (0 <= row["end_diff"] < CS) or not (0 <= row["start_diff"] < CS) or not frames:
            row.update(verdict="DOES_NOT_FIT")
            out.write("\t".join(str(row.get(c, "")) for c in COLS) + "\n"); logf.write(json.dumps(row, ensure_ascii=False) + "\n")
            continue
        # 1. the surviving part, from the mirror file
        nchk = nbad = 0
        for p, ss, kind in frames:
            if p + ss > live:
                break
            mirror.seek(p); b = mirror.read(need_bytes(kind, ss)); nchk += 1
            if not frame_ok(kind, b, ss):
                nbad += 1
        row.update(live_frames_checked=nchk, live_frames_bad=nbad)
        if nchk == 0 or nbad:
            row.update(verdict="LIVE_PART_DISAGREES" if nbad else "NOTHING_TO_CHECK_IN_LIVE_PART")
            out.write("\t".join(str(row.get(c, "")) for c in COLS) + "\n"); logf.write(json.dumps(row, ensure_ascii=False) + "\n")
            continue
        row["verdict"] = "MATCH"
        Jm = mpos // CS

        # 2. contiguous before the moov?
        def g(j, M=M, Jm=Jm):
            return M - (Jm - j)

        def good_back(i):
            p, ss, kind = frames[i]
            nb = need_bytes(kind, ss)
            return frame_ok(kind, read_mapped(p, nb, g), ss)
        N = len(frames)
        if not good_back(N - 1):
            row.update(back_good_from=mpos, back_note="last frame does not fit")
        else:
            lo, hi = 0, N - 1                        # find the smallest i with good_back(i), assuming a good suffix
            if good_back(0):
                hi = 0
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if good_back(mid):
                    hi = mid
                else:
                    lo = mid
            i0 = hi
            tests = list(range(i0, min(N, i0 + 20))) + [random.randrange(i0, N) for _ in range(64)]
            bad = [i for i in tests if not good_back(i)]
            row.update(back_good_from=frames[i0][0], back_frame=i0,
                       back_note="ok" if not bad else "not one stretch: %d of %d tests fail" % (len(bad), len(tests)))
            lo_c, hi_c = g(frames[i0][0] // CS), M + ncl - 1
            row["back_in_use"] = sum(allocated(c) for c in range(max(2, lo_c), hi_c + 1))
            if frames[i0][0] < live:                  # the stretch reaches into the surviving part: same bytes?
                js = sorted(set([max(0, frames[i0][0] // CS + 1), L - 1, (frames[i0][0] // CS + L) // 2]))
                def mread(off, n):
                    mirror.seek(off); return mirror.read(n)
                same = all(read_mapped(j * CS, CS, g) == mread(j * CS, CS) for j in js if j < L)
                row["back_note"] += "; reaches the surviving part (%s)" % ("same bytes" if same else "DIFFERENT bytes")

        # 3. forward from the cut, passing over other files' clusters, following own old links
        cl = []

        def fwd(j, cl=cl, last=last, L=L):
            while len(cl) <= j - L:
                prev = cl[-1] if cl else last
                nx = prev + 1
                fl = FAT[prev] if cl else 0
                if 2 <= fl < NF and not allocated(prev):
                    nx = fl
                else:
                    n0 = nx
                    while nx < NF and foreign(nx) and nx - n0 < 4096:
                        nx += 1
                if nx >= NF:
                    return None
                cl.append(nx)
            return cl[j - L]
        fg = mpos; nread = 0
        for p, ss, kind in frames:
            if p + ss <= live:
                continue
            nb = need_bytes(kind, ss)
            b = read_mapped(p, nb, fwd, mirror, live); nread += nb
            if not frame_ok(kind, b, ss):
                fg = p; break
            if nread > (4 << 30):
                fg = p; row["note"] = "forward look stopped after 4 GB"; break
        row["forward_good_until"] = fg
        row["fat_next"] = FAT[M]; row["fat_preds"] = ",".join(map(str, preds(M)))

        # 4. the old FAT chain followed backward from the moov (one link more than needed: does it join the cut?)
        seq, why = chain_back(M, Jm - L + 1)
        j0 = Jm - len(seq) + 1

        def h(j, seq=seq, j0=j0):
            k = j - j0
            return seq[k] if 0 <= k < len(seq) else None
        # frames in the part the chain covers (when it does not reach the cut, only frames starting inside it)
        miss = [f for f in frames if f[0] + f[1] > live and (j0 <= L or f[0] >= j0 * CS)]
        tests = miss[:50] + random.sample(miss, min(250, len(miss)))
        nbad = sum(not frame_ok(kd, read_mapped(p, need_bytes(kd, ss), h, mirror, live), ss) for p, ss, kd in tests)
        row.update(chain_back_from=max(0, j0) * CS, chain_back_stop=why,
                   chain_back_joins=int(j0 <= L - 1 and seq[L - 1 - j0] == last),
                   chain_back_test="%d of %d frames bad" % (nbad, len(tests)))
        row["took_s"] = round(time.time() - t0, 1)
        out.write("\t".join(str(row.get(c, "")) for c in COLS) + "\n"); out.flush()
        logf.write(json.dumps(row, ensure_ascii=False) + "\n"); logf.flush()
        print(json.dumps(row, ensure_ascii=False), flush=True)
    mirror.close()
out.close()
