#!/usr/bin/python3
"""
shared_complete.py - write out a cut video that tail_search.py followed to its very end (every frame checked out) but
did not write because a few of the clusters it runs through are in use by other files now (verdict
PROVEN_BUT_CLUSTERS_SHARED).  The whole file goes to REVIEW_ROOT/<mirror path>, with the list of the frames that lie
in those clusters (and their times), for the user to look at.
Read-only on the source and on the mirror; writes only REVIEW_ROOT/<mirror path> (never over an existing file) and one
JSON line per file to LOG.

  shared_complete.py DEVICE DUALWALK_DIR TARGETS.tsv COPY_MANIFEST MIRROR_ROOT REVIEW_ROOT LOG.jsonl
                     SEARCH_LOG.jsonl PATH... [--reserve-gb 150]

The placement is rebuilt from the same rules as tail_search.py (same disk snapshot), pinned at the places its search
log lists (file cluster -> disk cluster found); it must give the same number of clusters in use and of duplicates as
the log, and every video frame header must check out again in the written file, else the file is left as .partial and
the log says why.  Content of the clusters in use is written as it is on the disk now (not zeroed): those frames may
show damage.  Frames whose header checked out but whose body lies in clusters that nothing pins (just before a place
the search had to look for) are listed as "suspect", as tail_partial.py does.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, mmap, json, time, argparse, csv, unicodedata, shutil, hashlib, bisect, importlib.util

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import mp4lib
_spec = importlib.util.spec_from_file_location("trim_index", os.path.join(TOOLS, "trim_index.py"))
TI = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(TI)

ap = argparse.ArgumentParser()
for x in ("device", "dualwalk", "targets", "manifest", "mirror", "review", "log", "search_log"):
    ap.add_argument(x)
ap.add_argument("paths", nargs="+")
ap.add_argument("--reserve-gb", type=float, default=150)
ap.add_argument("--dry-run", action="store_true", help="rebuild and list only; write nothing, log nothing")
A = ap.parse_args()
REV = os.path.realpath(A.review); MIR = os.path.realpath(A.mirror)
for p in (REV, MIR, os.path.realpath(A.log)):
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


class Fail(Exception):
    pass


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
    def __init__(self, live, last):
        self.L = live // CS; self.last = last; self.cl = []; self.jumps = 0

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


def nr3d_ok(b, ss):
    return (len(b) >= 28 and int.from_bytes(b[:4], "big") == ss and b[4:8] == b"NRAW"
            and b[8:16] == b"\x00\x00\x00\x0cNRFM" and b[24:28] == b"NRFH")


SLH = b"\xff\x20\x00\x04"


def template(good_frames):
    """the places of the slice headers (JPEG XS SLH: FF20 0004 + slice number) inside a frame, from frames of the
    surviving part; in a constant-size R3D NE frame they sit at the same places in every frame"""
    pos = None
    for b in good_frames:
        p = []; x = b.find(SLH)
        while x >= 0:
            p.append(x); x = b.find(SLH, x + 1)
        if [int.from_bytes(b[x + 4:x + 6], "big") for x in p] != list(range(len(p))) or len(p) < 2:
            return None
        if pos is None:
            pos = p
        elif p != pos:
            return None
    return pos


def marks_bad(b, ss, tmpl):
    """frame byte offsets where the frame structure does not check out: frame header, every slice header, end mark"""
    bad = []
    if not nr3d_ok(b, ss):
        bad.append(0)
    for k, x in enumerate(tmpl):
        if b[x:x + 6] != SLH + k.to_bytes(2, "big"):
            bad.append(x)
    if b[ss - 2:ss] != b"\xff\x11":
        bad.append(ss - 2)
    return bad


def write_log(row):
    with open(A.log, "a", encoding="utf-8", errors="surrogateescape") as lf:
        lf.write(json.dumps(row, ensure_ascii=False) + "\n")


def time_of(tr, s):
    """start time in seconds of sample s of a track (from stts, without listing every sample)"""
    t = 0
    for cnt, delta in tr.stts:
        if s < cnt:
            return round((t + s * delta) / tr.timescale, 3)
        t += cnt * delta; s -= cnt
    return round(t / tr.timescale, 3)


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
    t0 = time.time(); k = norm(path); row = dict(path=path); tmp = None
    try:
        t = targets.get(k); prev = found_before.get(k)
        if not t or not prev:
            raise Fail("not in the targets or in the search log")
        if prev.get("verdict") != "PROVEN_BUT_CLUSTERS_SHARED":
            raise Fail("search log verdict is %s, not PROVEN_BUT_CLUSTERS_SHARED" % prev.get("verdict"))
        slog = prev.get("search_log") or []
        if len(slog) != prev.get("searches") or any(s.get("found") is None for s in slog):
            raise Fail("the search log does not list every place found")
        dst = dst_of.get(k, path); mfile = os.path.join(MIR, dst)
        live = int(t["live"]); fsize = int(t["file_bytes"])
        if fsize != prev.get("file_bytes") or live != prev.get("live"):
            raise Fail("targets and search log disagree on the sizes")
        if not os.path.isfile(mfile) or os.path.getsize(mfile) != live or live % CS:
            raise Fail("no usable mirror file")
        last, seen = live_last(int(t["first"]), live, t["nofat"] == "1")
        if seen != live // CS:
            raise Fail("live chain broken")
        moov, mpos = mp4lib.read_moov(mfile)
        trs = mp4lib.tracks(moov)
        vt = [i for i, tr in enumerate(trs) if tr.fourcc == "NR3D"]
        if len(vt) != 1:
            raise Fail("not one RED NR3D video track (this tool only handles R3D NE)")
        vt = vt[0]
        # units of the file: each video frame (offset, size, track, sample number, 1); each chunk of the other
        # tracks (offset, bytes, track, first sample, samples in it) - audio has one "sample" per audio frame
        units = []
        for off, ti, si, n, nb in mp4lib.file_chunks(trs):
            if ti == vt:
                p = off
                for q in range(n):
                    ss = trs[ti].sample_size(si + q)
                    units.append((p, ss, ti, si + q, 1)); p += ss
            else:
                units.append((off, nb, ti, si, n))
        units.sort()
        if max(u[0] + u[1] for u in units) > fsize:
            raise Fail("the index does not fit the file size")
        frames = [u for u in units if u[2] == vt]
        starts = [u[0] for u in frames]
        # ---------------------------------------------------------------- rebuild the placement from the search log
        P = Placement(live, last)
        pins = {}
        for s in slog:
            X = s["file_cluster"]
            if s["at"] // CS != X:
                raise Fail("search log entry does not fit its cluster")
            pins[X] = s["found"]
        nclus = -(-fsize // CS)
        for j in range(P.L, nclus):
            if j in pins:
                P.cluster_of(j - 1) if j - 1 >= P.L else None
                P.pin(j, pins[j])
            elif P.cluster_of(j) is None:
                raise Fail("placement runs off the end of the disk")
        used = P.cl[:nclus - P.L]
        if len(used) != nclus - P.L:
            raise Fail("placement incomplete")
        dup = len(used) - len(set(used))
        shared = [(P.L + i, c) for i, c in enumerate(used) if allocated(c)]
        row.update(dst=dst, file_bytes=fsize, live=live, clusters=len(used), jumps=P.jumps,
                   clusters_in_use=len(shared), duplicate_clusters=dup)
        if len(shared) != prev.get("clusters_in_use") or dup != prev.get("duplicate_clusters", 0):
            raise Fail("rebuilt placement differs from the search log (%d in use, %d duplicates)" % (len(shared), dup))
        # ---------------------------------------------------------------- frames touched by the clusters in use
        uoffs = [u[0] for u in units]
        shared_list = []
        for j, c in shared:
            lo, hi = j * CS, (j + 1) * CS
            a = max(0, bisect.bisect_right(uoffs, lo) - 1); hits = []
            while a < len(units) and units[a][0] < hi:
                u = units[a]; tr = trs[u[2]]
                if u[0] + u[1] > lo:
                    if u[2] == vt:
                        hits.append(dict(track=tr.fourcc, frame=u[3], second=time_of(tr, u[3])))
                    else:                                  # the part of this chunk inside the cluster, as time
                        per = u[1] / u[4]
                        s0 = u[3] + int(max(0, lo - u[0]) // per); s1 = u[3] + int(-(-(min(hi, u[0] + u[1]) - u[0]) // per))
                        hits.append(dict(track=tr.fourcc, from_second=time_of(tr, s0), to_second=time_of(tr, s1)))
                a += 1
            shared_list.append(dict(file_cluster=j, disk_cluster=c, owner_now="in use (bitmap)", hits=hits))
        # ---------------------------------------------------------------- suspect frames (as in tail_partial.py)
        suspect = []
        for s in slog:
            X = s["file_cluster"]; q = s["at"]
            i = bisect.bisect_left(starts, q)
            if i >= len(frames) or starts[i] != q:
                raise Fail("search place %d is not a frame start" % q)
            pinned_from = starts[i - 1] if i else live
            a = pinned_from // CS
            before = P.cluster_of(X - 1) if X - 1 >= P.L else last
            if X - 1 <= a or before == s["found"] - 1:
                continue
            lo, hi = (a + 1) * CS, X * CS
            fi = i - 1
            while fi >= 0 and frames[fi][0] + frames[fi][1] > lo:
                f = frames[fi]
                if f[0] < hi:
                    suspect.append(dict(frame=f[3], second=time_of(trs[vt], f[3]), file_clusters=[a + 1, X - 1]))
                fi -= 1
        # ---------------------------------------------------------------- frame structure: template, then the listed frames
        live_frames = [f_ for f_ in frames if f_[0] + f_[1] <= live]
        pick = live_frames[::max(1, len(live_frames) // 8)][:8]
        gb = []
        with open(mfile, "rb") as m:
            for f_ in pick:
                m.seek(f_[0]); gb.append(m.read(f_[1]))
        tmpl = template(gb) if gb else None
        if tmpl is None or any(marks_bad(b_, len(b_), tmpl) for b_ in gb):
            raise Fail("the frames of the surviving part have no fixed slice layout")
        row["slice_layout"] = dict(slices=len(tmpl), first=tmpl[0], step=tmpl[1] - tmpl[0] if len(tmpl) > 1 else None)

        def frame_bytes(off, ss):
            out = []; p_ = off
            while p_ < off + ss:
                if p_ < live:
                    n_ = min(off + ss, live) - p_
                    with open(mfile, "rb") as m:
                        m.seek(p_); out.append(m.read(n_))
                    p_ += n_; continue
                j = p_ // CS; c = used[j - P.L]
                blk = os.pread(fd, CS, heap + (c - 2) * CS)
                a_ = p_ - j * CS; n_ = min(CS - a_, off + ss - p_)
                out.append(blk[a_:a_ + n_]); p_ += n_
            return b"".join(out)

        fr_at = {f_[3]: f_ for f_ in frames}
        def frame_check(fn):
            off, ss = fr_at[fn][0], fr_at[fn][1]
            bad_ = marks_bad(frame_bytes(off, ss), ss, tmpl)
            return dict(structure_ok=not bad_, bad_file_clusters=sorted({(off + x) // CS for x in bad_}))
        for s in suspect:
            s.update(frame_check(s["frame"]))

        # ---------------------------------------------------------------- repair the frames that do not check out
        # The wrong clusters of such a frame are a run between a good cluster (left) and a pinned one (right).  Tried:
        # the run carried on straight from the left one, ended straight before the right one, or the first part one
        # way and the rest the other way.  A way is taken only when the whole frame then checks out (frame header,
        # all its slice headers at their places with their numbers, end mark), every moved cluster holds at least one
        # of those marks, none is used elsewhere in the file, and no other way also checks out with other clusters.
        used_set = set(used)
        def place_try(fn, assign):
            off, ss = fr_at[fn][0], fr_at[fn][1]
            save = {j: used[j - P.L] for j in assign}
            for j, c in assign.items():
                used[j - P.L] = c
            ok = not marks_bad(frame_bytes(off, ss), ss, tmpl)
            for j, c in save.items():
                used[j - P.L] = c
            return ok

        def marks_in(fn, j):
            off = fr_at[fn][0]
            return sum(1 for x in [0] + tmpl + [fr_at[fn][1] - 2] if j * CS <= off + x < (j + 1) * CS)

        def cluster_marks(fn, j, c):
            """(marks expected in file cluster j of frame fn, how many of them disk cluster c carries)"""
            off, ss = fr_at[fn][0], fr_at[fn][1]
            blk = os.pread(fd, CS, heap + (c - 2) * CS); n_ = m_ = 0
            exp = [(0, ss.to_bytes(4, "big") + b"NRAW")] + [(x, SLH + k.to_bytes(2, "big")) for k, x in enumerate(tmpl)] \
                + [(ss - 2, b"\xff\x11")]
            for x, val in exp:
                p_ = off + x - j * CS
                if 0 <= p_ and p_ + len(val) <= CS:
                    n_ += 1; m_ += blk[p_:p_ + len(val)] == val
            return n_, m_

        repairs = []
        for s in suspect:
            if s["structure_ok"]:
                continue
            fn = s["frame"]; bj = s["bad_file_clusters"]; j0, j1 = bj[0], bj[-1]
            rep = dict(frame=fn, second=s["second"], run=[j0, j1])
            if j0 - 1 < P.L or j1 + 1 >= nclus:
                rep["result"] = "no anchors"; repairs.append(rep); continue
            Lc = used[j0 - 1 - P.L]; Rc = used[j1 + 1 - P.L]
            old = {j: used[j - P.L] for j in range(j0, j1 + 1)}
            others = used_set - set(old.values())          # the run's own clusters are being replaced
            ways = []
            for sp in range(j0, j1 + 2):
                assign = {}
                for j in range(j0, j1 + 1):
                    assign[j] = Lc + (j - j0 + 1) if j < sp else Rc - (j1 + 1 - j)
                if any(c < 2 or c >= NF for c in assign.values()):
                    continue
                if any(c in others for c in assign.values()):
                    continue
                if len(set(assign.values())) != len(assign):
                    continue
                if any(marks_in(fn, j) == 0 for j in assign):
                    continue
                if place_try(fn, assign):
                    ways.append((sp, assign))
            distinct = {tuple(sorted(a.items())) for _, a in ways}
            same_bytes = False
            if len(distinct) > 1:                          # several ways: fine only if they give the same bytes
                contents = set()
                for _, a in ways:
                    contents.add(b"".join(os.pread(fd, CS, heap + (c - 2) * CS) for _, c in sorted(a.items())))
                same_bytes = len(contents) == 1
                rep["ways"] = len(distinct); rep["ways_same_bytes"] = same_bytes
            if len(distinct) == 1 or same_bytes:
                sp, assign = ways[0]
                for j, c in assign.items():
                    used_set.discard(used[j - P.L]); used[j - P.L] = c; used_set.add(c)
                rep.update(result="fixed", split=sp, left=Lc, right=Rc,
                           moved={str(j): [old[j], c] for j, c in assign.items() if old[j] != c},
                           now_in_use=[c for c in assign.values() if allocated(c)])
                s.update(frame_check(fn)); s["repaired"] = True
            else:
                rep["result"] = "ambiguous (%d ways)" % len(distinct) if distinct else "not found"
            if A.dry_run:                                  # what lies around the run, for the person reading the log
                rep["around"] = []
                for j in range(j0 - 2, j1 + 3):
                    c = used[j - P.L]
                    rep["around"].append("%d:%d%s fat=%d marks=%s L=%s R=%s" % (
                        j, c, "*" if allocated(c) else "", FAT[c], cluster_marks(fn, j, c),
                        cluster_marks(fn, j, Lc + (j - j0 + 1)), cluster_marks(fn, j, Rc - (j1 + 1 - j))))
            repairs.append(rep)
        shared = [(P.L + i, c) for i, c in enumerate(used) if allocated(c)]
        shared_list = []
        for j, c in shared:
            lo, hi = j * CS, (j + 1) * CS
            a = max(0, bisect.bisect_right(uoffs, lo) - 1); hits = []
            while a < len(units) and units[a][0] < hi:
                u = units[a]; tr = trs[u[2]]
                if u[0] + u[1] > lo:
                    if u[2] == vt:
                        hits.append(dict(track=tr.fourcc, frame=u[3], second=time_of(tr, u[3])))
                        hits[-1].update(frame_check(u[3]))
                    else:
                        hits.append(dict(track=tr.fourcc))
                a += 1
            shared_list.append(dict(file_cluster=j, disk_cluster=c, hits=hits))
        row.update(repairs=repairs, clusters_in_use_after_repair=len(shared))

        # ---------------------------------------------------------------- which clip each frame comes from
        # Byte 770 of the frame header (NRFH) counts frames modulo 63 (values 0x40..0x7f without 0x5f); in the
        # surviving part it is (frame + n0) mod 63 for every frame.  A frame of another clip recorded with the same
        # settings has the same layout and passes every structure check, but its counter is off by that clip's own
        # start value: d = (counter index - frame - n0) mod 63 is 0 for our frames.
        CYC = [x for x in range(0x40, 0x80) if x != 0x5f]
        def counter(b, ss):
            return CYC.index(b[20 + 770]) if len(b) > 790 and b[20 + 770] in CYC else None
        cnt_live = []
        with open(mfile, "rb") as m:
            for f_ in live_frames:
                m.seek(f_[0]); cnt_live.append(counter(m.read(800), f_[1]))
        n0 = cnt_live[0] if cnt_live else None
        if n0 is None or any(c_ is None or c_ != (f_[3] + n0) % 63 for c_, f_ in zip(cnt_live, live_frames)):
            raise Fail("the frame counter does not run evenly in the surviving part")
        row["frame_counter_n0"] = n0

        def d_of(fn):
            off, ss = fr_at[fn][0], fr_at[fn][1]
            c_ = counter(frame_bytes(off, 800), ss)
            return None if c_ is None else (c_ - fn - n0) % 63
        if A.dry_run:
            probe = sorted(set(list(range(len(live_frames), len(frames), 500)) +
                               [f_ for s in slog for f_ in (bisect.bisect_left(starts, s["at"]) - 1,
                                                            bisect.bisect_left(starts, s["at"]))]))
            prof = []
            for fn in probe:
                d_ = d_of(fn)
                if not prof or prof[-1][2] != d_:
                    prof.append([fn, fn, d_])
                else:
                    prof[-1][1] = fn
            row["clip_profile"] = prof
        row.update(shared_clusters=shared_list, suspect_frames=suspect)
        if A.dry_run:
            row["result"] = "dry_run"; print(json.dumps(row, ensure_ascii=False), flush=True)
            continue
        # ---------------------------------------------------------------- write
        dest = os.path.join(REV, dst); tmp = dest + ".partial"
        if os.path.lexists(dest):
            raise Fail("a file exists there already")
        have = os.path.getsize(tmp) if os.path.exists(tmp) else 0
        if shutil.disk_usage(REV).free < fsize - have + A.reserve_gb * 1e9:
            raise Fail("not enough free space on the rescue disk")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        # every frame reaching into the missing part is checked whole (frame header, all slice headers, end mark)
        # in the stream being written; frames that fail are listed, not fixed
        hsh = hashlib.sha256(); pos = 0; bad = []
        fi = next(i_ for i_, f_ in enumerate(frames) if f_[0] + f_[1] > live)
        pstart = frames[fi][0]; pend = bytearray()
        RUN = 256                                         # clusters per read at most (64 MB)
        with open(mfile, "rb") as m, open(tmp, "wb") as o_:
            while pos < live:
                b = m.read(min(64 << 20, live - pos))
                if not b:
                    raise Fail("mirror file short at %d" % pos)
                o_.write(b); hsh.update(b)
                if pos + len(b) > pstart:
                    pend += b[max(0, pstart - pos):]
                pos += len(b)
            j = P.L
            while j < nclus:
                c0 = used[j - P.L]; n = 1
                while j + n < nclus and n < RUN and used[j + n - P.L] == c0 + n:
                    n += 1
                want_b = min(n * CS, fsize - j * CS)
                b = os.pread(fd, n * CS, heap + (c0 - 2) * CS)   # whole clusters: the raw device wants whole sectors
                if len(b) != n * CS:
                    raise Fail("short read on the source at cluster %d" % c0)
                b = b[:want_b]
                o_.write(b); hsh.update(b); pend += b
                end = pstart + len(pend)
                while fi < len(frames) and frames[fi][0] + frames[fi][1] <= end:
                    off, ss = frames[fi][0], frames[fi][1]
                    bad_ = marks_bad(pend[off - pstart:off - pstart + ss], ss, tmpl)
                    if bad_:
                        bad.append(dict(frame=frames[fi][3], second=time_of(trs[vt], frames[fi][3]),
                                        bad_file_clusters=sorted({(off + x) // CS for x in bad_})))
                        if len(bad) > 200:
                            raise Fail("more than 200 frames do not check out; the placement is wrong (left at %s)" % tmp)
                    fi += 1
                cut = (frames[fi][0] if fi < len(frames) else end) - pstart
                del pend[:cut]; pstart += cut
                j += n
            o_.flush(); os.fsync(o_.fileno())
        if os.path.getsize(tmp) != fsize:
            raise Fail("written size differs")
        if fi != len(frames):
            raise Fail("not every frame was checked (%d of %d)" % (fi, len(frames)))
        row.update(frames_structure_bad=bad, frames_structure_checked=len(frames) - len(live_frames))
        nr = TI.nr3d(tmp)                                 # checked again, from the written file and its own index
        bad_n, n_chk = nr
        row.update(frames_checked=n_chk, frames_bad=bad_n, check="RED frame headers in the written file; "
                   "frame header + every slice header + end mark of each frame while writing")
        if n_chk != len(frames) or bad_n > len(bad):
            raise Fail("RED frame headers wrong in the written file; left at " + tmp)
        os.rename(tmp, dest)
        st = os.stat(mfile); os.utime(dest, (st.st_mtime, st.st_mtime))
        row.update(result="complete_for_review", dest=dest, sha256=hsh.hexdigest(), bytes=fsize,
                   seconds=round(trs[vt].duration / trs[vt].timescale, 3), video_frames=len(frames))
    except Fail as e:
        row.update(result="failed", why=str(e))
    row["took_s"] = round(time.time() - t0, 1)
    write_log(row)
    print(json.dumps(row, ensure_ascii=False), flush=True)
