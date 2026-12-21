#!/usr/bin/python3
"""
r3dne_complete.py - complete a cut RED R3D NE clip (Nikon: an NR3D video track in ISO-BMFF, every frame the same size)
whose index survived, from the source disk, checking every frame for its structure AND for being a frame of THIS clip.

  r3dne_complete.py DEVICE DUALWALK_DIR TARGETS.tsv COPY_MANIFEST MIRROR_ROOT OUT_ROOT REVIEW_ROOT PLAYABLE_ROOT
                    SUPERSEDED_ROOT LOG.jsonl PATH... [--window 8192] [--reserve-gb 150]

Why a tool of its own: clips recorded with the same settings have the same layout, so at the same place in its file a
frame of another clip passes the frame-header check of tail_search.py (and its slice headers too).  What tells clips
apart is the frame counter in each frame header (byte 770 of NRFH: hi | (u XOR mask), u = (frame + u0) mod 63), which
runs evenly within a clip; hi (the top two bits, 0x40 or 0x80), mask and u0 are learnt from the surviving part.

Every frame reaching into the missing part must show: its header (an NRAW box of the frame size, NRFM, NRFH), the
counter of THIS clip, every slice header (JPEG XS SLH FF20 0004 + slice number) at the places the frames of the
surviving part have them, and the end mark FF11.  Placement rules as in tail_search.py (the next cluster, passing over
clusters in use or carrying an old link; the old link of a free cluster is followed).  Where a frame fails, its first
failing mark names the first wrong cluster X; free clusters after (then before) the cluster placed before X are
searched for the one that makes this frame and the next two pass (if no free one does, clusters in use are tried and
marked).  A run of clusters lying straight one after the other on the disk is "confirmed" when a frame header with
this clip's counter lies in it; frames in runs without one are listed as "suspect" (slice places checked, the clip not).

The file is written while walking (sha256 kept) to REVIEW_ROOT/<mirror path>.partial, only up to where nothing can
change any more.  At the end:
  * every frame found: no cluster in use and no suspect frame -> OUT_ROOT/<mirror path>, else REVIEW_ROOT/<mirror path>;
  * stopped at frame k: the part before frame k gets a shortened index in place (trim_index.trim, header only) and goes
    to PLAYABLE_ROOT/<mirror path> (an earlier file there is first moved to SUPERSEDED_ROOT, never deleted).
Read-only on the source and on the mirror.  One JSON line per file to LOG.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, mmap, json, time, argparse, csv, unicodedata, shutil, hashlib, bisect, collections
import importlib.util

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import mp4lib
_spec = importlib.util.spec_from_file_location("trim_index", os.path.join(TOOLS, "trim_index.py"))
TI = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(TI)

ap = argparse.ArgumentParser()
for x in ("device", "dualwalk", "targets", "manifest", "mirror", "out", "review", "playable", "superseded", "log"):
    ap.add_argument(x)
ap.add_argument("paths", nargs="+")
ap.add_argument("--window", type=int, default=8192)
ap.add_argument("--reserve-gb", type=float, default=150)
A = ap.parse_args()
OUT = os.path.realpath(A.out); REV = os.path.realpath(A.review); PLAY = os.path.realpath(A.playable)
SUP = os.path.realpath(A.superseded); MIR = os.path.realpath(A.mirror)
for p in (OUT, REV, PLAY, SUP, MIR, os.path.realpath(A.log)):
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
CNT = 20 + 770                                              # place of the counter byte in a frame


def counter_byte(fn, mask, u0, hi=0x40):
    """the frame counter byte of frame fn: hi | (u XOR mask), u = (fn + u0) mod 63 (hi, mask and u0 per clip;
    hi, the top two bits, is 0x40 in most clips and 0x80 in others)"""
    return hi | (((fn + u0) % 63) ^ mask)


def learn_counter(pairs):
    """(mask, u0, hi) that give every (frame number, counter byte) of the surviving part; None unless exactly one
    prediction fits"""
    his = {b & 0xc0 for fn, b in pairs}
    if len(his) != 1:
        return None
    hi = his.pop()
    fits = [(mk, u0) for mk in range(64) for u0 in range(63)
            if all(b == counter_byte(fn, mk, u0, hi) for fn, b in pairs)]
    if not fits:
        return None
    if len({tuple(counter_byte(fn, mk, u0, hi) for fn in range(126)) for mk, u0 in fits}) != 1:
        return None                                         # too few frames to tell
    return fits[0] + (hi,)
SLH = b"\xff\x20\x00\x04"
PREFETCH = 64                                               # clusters read at once when the next ones lie straight on


class Fail(Exception):
    pass


def norm(path):
    return unicodedata.normalize("NFC", "/".join(c.translate(SFM).rstrip(" .") for c in path.split("/")))


# ------------------------------------------------- the same placement rules as tail_search.py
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
        self.cl = []; self.cache = collections.OrderedDict(); self.jumps = 0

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
            nx = self.propose_next(self.cl[-1]) if self.cl else self.propose_next(self.last, first=True)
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

    def put(self, c, b):
        self.cache[c] = b; self.cache.move_to_end(c)
        while len(self.cache) > 2048:
            self.cache.popitem(last=False)

    def block(self, c):
        b = self.cache.get(c)
        if b is None:
            n = 1
            while n < PREFETCH and c + n < NF and (c + n) not in self.cache:
                n += 1
            data = os.pread(fd, n * CS, heap + (c - 2) * CS)
            if len(data) < CS:
                return b""
            for k in range(len(data) // CS):
                self.put(c + k, data[k * CS:(k + 1) * CS])
            b = self.cache[c]
        else:
            self.cache.move_to_end(c)
        return b

    def read(self, off, n):
        out = []
        if off < self.live:
            k = min(n, self.live - off); self.m.seek(off); out.append(self.m.read(k)); off += k; n -= k
        while n > 0:
            j = off // CS
            c = self.cluster_of(j)
            if c is None:
                break
            blk = self.block(c); a = off - j * CS; b = blk[a:a + min(n, CS - a)]
            if not b:
                break
            out.append(b); off += len(b); n -= len(b)
        return b"".join(out)


def write_log(row):
    with open(A.log, "a", encoding="utf-8", errors="surrogateescape") as lf:
        lf.write(json.dumps(row, ensure_ascii=False) + "\n")


def time_of(tr, s):
    t = 0
    for cnt, delta in tr.stts:
        if s < cnt:
            return round((t + s * delta) / tr.timescale, 3)
        t += cnt * delta; s -= cnt
    return round(t / tr.timescale, 3)


# ---------------------------------------------------------------------------------------------------- inputs
targets = {norm(t["path"]): t for t in csv.DictReader(open(A.targets, encoding="utf-8", errors="surrogateescape"),
                                                       delimiter="\t")}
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
    t0 = time.time(); k = norm(path); row = dict(path=path); tmp = None
    try:
        t = targets.get(k)
        if not t:
            raise Fail("not in the targets")
        dst = dst_of.get(k, path); mfile = os.path.join(MIR, dst)
        live = int(t["live"]); fsize = int(t["file_bytes"])
        row.update(dst=dst, live=live, file_bytes=fsize)
        if not os.path.isfile(mfile) or os.path.getsize(mfile) != live or live % CS:
            raise Fail("no usable mirror file")
        last, seen = live_last(int(t["first"]), live, t["nofat"] == "1")
        if seen != live // CS:
            raise Fail("live chain broken")
        moov, mpos = mp4lib.read_moov(mfile)
        trs = mp4lib.tracks(moov)
        vts = [i for i, tr in enumerate(trs) if tr.fourcc == "NR3D"]
        if len(vts) != 1:
            raise Fail("not one RED NR3D video track")
        vt = vts[0]; V = trs[vt]
        frames = []                                    # (offset, size, frame number)
        ends = []
        for off, ti, si, n, nb in mp4lib.file_chunks(trs):
            p = off
            for q in range(n):
                ss = trs[ti].sample_size(si + q)
                if ti == vt:
                    frames.append((p, ss, si + q))
                p += ss
            ends.append(p)
        frames.sort()
        if max(ends) > fsize:
            raise Fail("the index does not fit the file size")
        # ---- what a frame of this clip looks like, from the surviving part
        live_frames = [f_ for f_ in frames if f_[0] + f_[1] <= live]
        if len(live_frames) < 8:
            raise Fail("too few frames in the surviving part to learn from")
        with open(mfile, "rb") as m:
            def lf(f_):
                m.seek(f_[0]); return m.read(f_[1])
            b0 = lf(live_frames[0])
            tmpl = []; x = -1                          # slice k's header is the first FF20 0004 + k after slice k-1's
            while True:
                x = b0.find(SLH + len(tmpl).to_bytes(2, "big"), x + 1)
                if x < 0:
                    break
                tmpl.append(x)
            if len(tmpl) < 2:
                raise Fail("no slice layout in the first frame")
            pairs = []
            for f_ in live_frames:
                m.seek(f_[0] + CNT); pairs.append((f_[2], m.read(1)[0]))
            fit = learn_counter(pairs)
            if fit is None:
                raise Fail("the frame counter does not run evenly in the surviving part")
            mask, u0, chi = fit                         # chi, not hi: the searches below use lo, hi for spans
            for f_ in live_frames[::max(1, len(live_frames) // 8)]:
                b_ = lf(f_)
                if any(b_[x:x + 6] != SLH + i.to_bytes(2, "big") for i, x in enumerate(tmpl)) or b_[-2:] != b"\xff\x11":
                    raise Fail("the slice layout differs between frames of the surviving part")
        row.update(frame_counter=dict(mask=mask, u0=u0, hi=chi), slices=len(tmpl), frames=len(frames),
                   frames_in_surviving_part=len(live_frames))

        def marks(fi):
            """(offset in the file, expected bytes) of every mark of frame fi, in order"""
            off, ss, fn = frames[fi]
            out = [(off, ss.to_bytes(4, "big") + b"NRAW\x00\x00\x00\x0cNRFM"), (off + 24, b"NRFH"),
                   (off + CNT, bytes([counter_byte(fn, mask, u0, chi)]))]
            out += [(off + x, SLH + i.to_bytes(2, "big")) for i, x in enumerate(tmpl)]
            out.append((off + ss - 2, b"\xff\x11"))
            return out

        def check(fi, P):
            """None when frame fi passes; else the file offset of its first failing mark"""
            off, ss, fn = frames[fi]
            b = P.read(off, ss)
            for pos, val in marks(fi):
                a = pos - off
                if b[a:a + len(val)] != val:
                    return pos
            return None

        # ---- free space
        dest_rev = os.path.join(REV, dst); tmp = dest_rev + ".partial"
        for d_ in (os.path.join(OUT, dst), dest_rev):
            if os.path.lexists(d_):
                raise Fail("a file exists already at " + d_)
        have = os.path.getsize(tmp) if os.path.exists(tmp) else 0
        if shutil.disk_usage(REV).free < fsize - have + A.reserve_gb * 1e9:
            raise Fail("not enough free space on the rescue disk")
        os.makedirs(os.path.dirname(tmp), exist_ok=True)
        # ---- walk
        P = Placement(mfile, live, last)
        hsh = hashlib.sha256(); o_ = open(tmp, "wb"); written = 0

        def flush(upto):
            global written
            while written < upto:
                n = min(64 << 20, upto - written)
                b = P.read(written, n)
                if len(b) != n:
                    raise Fail("short read at %d" % written)
                o_.write(b); hsh.update(b); written += n

        searches = []; status = "PROVEN"
        fi = next(i for i, f_ in enumerate(frames) if f_[0] + f_[1] > live)
        last_report = time.time()
        while fi < len(frames):
            off, ss, fn = frames[fi]
            flush(max(written, min(off // CS * CS, fsize)))          # before this frame's first cluster: final
            bad = check(fi, P)
            if bad is None:
                fi += 1
                if time.time() - last_report > 600:
                    print(json.dumps(dict(path=path, at_frame=fn, of=len(frames), written_gb=round(written / 1e9, 1),
                                          searches=len(searches), jumps=P.jumps)), flush=True)
                    last_report = time.time()
                continue
            X = bad // CS
            if X < P.L:
                status = "BAD_FRAME_IN_SURVIVING_PART"; break
            if searches and searches[-1]["file_cluster"] == X and searches[-1]["at"] == bad:
                status = "LOOP"; break
            used_set = set(P.cl[:X - P.L])
            prev_disk = P.cluster_of(X - 1) if X - 1 >= P.L else P.last
            proposed = P.cluster_of(X)
            exp = []                                   # marks of this frame and the next two that fall in cluster X
            for f2 in range(fi, min(fi + 3, len(frames))):
                for pos, val in marks(f2):
                    if X * CS <= pos and pos + len(val) <= (X + 1) * CS:
                        exp.append((pos - X * CS, val))
            found = None; tested = 0; in_use = False
            spans = [(prev_disk + 1, prev_disk + 1 + A.window), (max(2, prev_disk - A.window), prev_disk)]
            for allow_used in (False, True):
                for lo, hi in spans:
                    c = lo
                    while c < hi and found is None:
                        nblk = min(64, hi - c)
                        data = os.pread(fd, nblk * CS, heap + (c - 2) * CS)
                        for kk in range(len(data) // CS):
                            cc = c + kk
                            blk = data[kk * CS:(kk + 1) * CS]
                            if any(blk[a:a + len(v)] != v for a, v in exp):
                                continue
                            if cc in used_set or bool(allocated(cc)) != allow_used:
                                continue                # first pass: free clusters only; second: those in use
                            tested += 1; P.put(cc, blk)
                            save = list(P.cl); save_j = P.jumps; P.pin(X, cc)
                            good = all(check(f2, P) is None for f2 in range(fi, min(fi + 3, len(frames))))
                            if good:
                                found = cc; in_use = bool(allocated(cc)); break
                            P.cl = save; P.jumps = save_j
                        c += nblk
                    if found is not None:
                        break
                if found is not None:
                    break
            searches.append(dict(file_cluster=X, at=bad, frame=fn, second=time_of(V, fn), proposed=proposed,
                                 before=prev_disk, found=found, tested=tested, in_use=in_use))
            if found is None:
                status = "NOT_FOUND"; break
            if len(searches) > 20000:
                status = "TOO_MANY_PIECES"; break
        good_until = frames[fi][0] if status != "PROVEN" and fi < len(frames) else fsize
        if status == "PROVEN":
            flush(fsize)
        else:
            flush(good_until)
        o_.flush(); os.fsync(o_.fileno()); o_.close()
        nclus = -(-good_until // CS)
        used = [P.cluster_of(j) for j in range(P.L, nclus)]
        # ---- runs straight on the disk, and whether a frame header of this clip confirms each
        heads = set((f_[0] + CNT) // CS for f_ in frames[:fi] if f_[0] + CNT >= live)   # clusters holding a counter
        runs = []; s0 = P.L
        for j in range(P.L + 1, nclus + 1):
            if j == nclus or used[j - P.L] != used[j - 1 - P.L] + 1:
                runs.append((s0, j - 1)); s0 = j
        suspect = []
        for a, b in runs:
            if a == P.L and used[0] == last + 1:
                continue                               # runs on from the surviving part
            if any(h_ in heads for h_ in range(a, b + 1)):
                continue
            lo, hi = a * CS, (b + 1) * CS
            i0 = max(0, bisect.bisect_right([f_[0] for f_ in frames], lo) - 1)
            for f_ in frames[i0:]:
                if f_[0] >= hi:
                    break
                if f_[0] + f_[1] > lo:
                    suspect.append(dict(frame=f_[2], second=time_of(V, f_[2]), file_clusters=[a, b]))
        in_use = [dict(file_cluster=P.L + i, disk_cluster=c) for i, c in enumerate(used) if c and allocated(c)]
        row.update(verdict=status, frames_good=fi if status != "PROVEN" else len(frames), good_until=good_until,
                   searches=len(searches), search_log=searches[:200], jumps=P.jumps, runs=len(runs),
                   clusters_in_use=in_use[:200], n_clusters_in_use=len(in_use), suspect_frames=suspect[:500],
                   n_suspect_frames=len(suspect), duplicate_clusters=len(used) - len(set(used)))
        if len(used) != len(set(used)):
            raise Fail("a disk cluster is used twice; left at " + tmp)
        if os.path.getsize(tmp) != good_until:
            raise Fail("written size differs; left at " + tmp)
        mt = os.stat(mfile).st_mtime
        if status == "PROVEN":
            dest = os.path.join(OUT, dst) if not in_use and not suspect else dest_rev
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            os.rename(tmp, dest); os.utime(dest, (mt, mt))
            row.update(result="complete" if dest.startswith(OUT + "/") else "complete_for_review", dest=dest,
                       sha256=hsh.hexdigest(), seconds=round(V.duration / V.timescale, 3))
        else:
            if good_until <= live:
                raise Fail("nothing found beyond the surviving part; left at " + tmp)
            fdp = os.open(tmp, os.O_RDWR)
            try:
                hdr, info = TI.trim(tmp, None, size=good_until, pread=lambda n, o: os.pread(fdp, n, o), header_only=True)
                os.pwrite(fdp, hdr, 0); os.fsync(fdp)
            finally:
                os.close(fdp)
            row.update(info)
            nr = TI.nr3d(tmp)
            if nr is None or nr[0] or nr[1] != info["video_frames_kept"]:
                raise Fail("frame headers wrong after shortening the index; left at " + tmp)
            dest = os.path.join(PLAY, dst)
            if os.path.lexists(dest):
                old = os.path.join(SUP, os.path.relpath(dest, os.path.dirname(PLAY)))
                if os.path.lexists(old):
                    raise Fail("an earlier file is in the way at " + old + "; left at " + tmp)
                os.makedirs(os.path.dirname(old), exist_ok=True)
                os.rename(dest, old); row["earlier_file_moved_to"] = old
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            os.rename(tmp, dest); os.utime(dest, (mt, mt))
            row.update(result="playable", dest=dest, sha256_before_new_index=hsh.hexdigest())
    except Fail as e:
        row.update(result="failed", why=str(e))
    row["took_s"] = round(time.time() - t0, 1)
    write_log(row)
    print(json.dumps({k_: v_ for k_, v_ in row.items() if k_ not in ("search_log", "suspect_frames", "clusters_in_use")},
                     ensure_ascii=False), flush=True)
