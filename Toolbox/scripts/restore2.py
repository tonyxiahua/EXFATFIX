#!/usr/bin/python3
"""
restore2.py - phase 2: give the 0-byte files their content back, using the pieces carve_free.py saved from the free
space (all kinds: found by signature, by FAT chain, deleted entries with names).  Successor of restore_names.py, which
only looked at signature pieces in one free run behind the folder.

  restore2.py MANIFEST.tsv ZERO_GROUPS.tsv ZERO_FILES.tsv RECOVERED_ROOT OUT_DIR [--apply] [--group N ...]
              [--extra-moves TSV ...] [--min-support 2]

Evidence, per 0-byte entry (only one-to-one, unambiguous matches are used):
  deleted twin   a deleted entry with the same file name and the same modification time (+-2 s) whose data was
                 saved complete (named/)                                                  -> proven
  embedded name  a RED chunk names itself in its header; exactly one piece has the name   -> proven
  capture time   the capture time inside a complete piece (EXIF date, QuickTime creation time; for videos also the
                 end = creation + duration) equals the entry's date up to ONE time-zone offset for the whole folder
                 (a multiple of 15 min, +-2 s).  The offset must be supported by >= min-support entries of the folder,
                 or by two independent times of the same video (start and end).  An entry is used only if exactly
                 one piece fits it and that piece fits no other entry.
Writes OUT_DIR/restore2_plan.tsv, restore2_groups.tsv, piece_times.json (cache).  With --apply the matched pieces are
renamed (same disk, no copy) to RECOVERED_ROOT/restored/<original path> with the entry's dates; restore2_moves.tsv
records every move.  Nothing is read from or written to the source volume.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, re, json, time, argparse, collections, struct, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

ap = argparse.ArgumentParser()
for x in ("manifest", "groups", "files", "root", "outdir"):
    ap.add_argument(x)
ap.add_argument("--apply", action="store_true")
ap.add_argument("--group", type=int, action="append", default=[])
ap.add_argument("--extra-moves", action="append", default=[])
ap.add_argument("--min-support", type=int, default=2)
ap.add_argument("--copy-manifest", default=RP.WORK + "/logs/copy_main.manifest.tsv")
A = ap.parse_args()
ROOT = os.path.realpath(A.root)
if RP.on_source(ROOT):
    sys.exit("refusing: RECOVERED_ROOT is on the source volume")
os.makedirs(A.outdir, exist_ok=True)
t0 = time.time()
TOL = 2


def log(m):
    print("%7.1fs %s" % (time.time() - t0, m), flush=True)


def unesc(s):
    return s.replace("\\t", "\t").replace("\\n", "\n").replace("\\\\", "\\")


# exFAT names as stored on the disk use private characters for what Windows forbids (SFM mapping): U+F028 is a
# trailing space, U+F022 a colon, ...  The mirror (copied through the mounted volume) has the real characters.
SFM = {0xF001 + i: chr(1 + i) for i in range(31)}
SFM.update({0xF020: '"', 0xF021: "*", 0xF022: ":", 0xF023: "<", 0xF024: ">", 0xF025: "?", 0xF026: "\\",
            0xF027: "|", 0xF028: " ", 0xF029: "."})


def norm(path):
    return unicodedata.normalize("NFC", "/".join(c.translate(SFM).rstrip(" .") for c in path.split("/")))


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")


# ------------------------------------------------------------------------------------------------ type classes
CLS = {}
for e in ("mp4", "mov", "m4v", "3gp", "insv"): CLS[e] = "video"
CLS["cr3"] = "cr3"
for e in ("jpg", "jpeg"): CLS[e] = "jpeg"
for e in ("arw", "nef", "dng", "cr2", "tif", "tiff", "pef", "orf", "rw2"): CLS[e] = "tiff"
CLS["raf"] = "raf"; CLS["r3d"] = "r3d"


def ext_of(name):
    b = name.rsplit("/", 1)[-1]
    return b.rsplit(".", 1)[-1].lower() if "." in b else ""


def entry_class(path):
    b = path.rsplit("/", 1)[-1]
    return None if b.startswith("._") else CLS.get(ext_of(b))


def piece_class(typ, dst):
    ext = ext_of(dst)
    if typ in ("isobmff", "qt"):
        return {"cr3": "cr3", "heic": None, "hif": None}.get(ext, "video")
    return {"jpeg": "jpeg", "tiff": "tiff", "raf": "raf", "r3d": "r3d"}.get(typ)


# ------------------------------------------------------------------------------------------------ pieces
Piece = collections.namedtuple("Piece", "status kind first clusters bytes sha typ exact complete mtime hint dst orig notes cls")
pieces = {}
with open(A.manifest, encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if len(p) < 16 or p[1] not in ("carved", "chain", "named", "named_frag") or not p[13]:
            continue
        dst = unesc(p[13])
        pieces[dst] = Piece(p[0], p[1], int(p[3]), int(p[4]), int(p[5]), p[6], p[7], p[8] == "1", p[9] == "1",
                            int(p[10] or 0), unesc(p[12]), dst, unesc(p[14]), unesc(p[15]), piece_class(p[7], dst))
log("pieces with a name or a known type: %d" % len(pieces))

moves_path = os.path.join(A.outdir, "restore2_moves.tsv")
moved = {}          # piece dst -> where it is now (relative to ROOT)
claimed = set()     # pieces already used for some file


def read_moves(path):
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        h = f.readline().rstrip("\n").split("\t")
        if "from" in h and "to" in h:
            a, b = h.index("from"), h.index("to")
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) > max(a, b):
                    moved[unesc(p[a])] = unesc(p[b]); claimed.add(unesc(p[a]))
        elif "action" in h and "parts" in h:                # assemble.py log
            ia, ip, idst = h.index("action"), h.index("parts"), h.index("dest")
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) <= ip:
                    continue
                for part in p[ip].split(";"):
                    part = part.split("@")[0]
                    if part.startswith(ROOT + "/"):
                        rel = os.path.relpath(part, ROOT); claimed.add(rel)
                        if p[ia] == "MOVE":
                            moved[rel] = os.path.join("restored", p[idst])


for x in A.extra_moves + [moves_path]:
    read_moves(x)
log("pieces already used: %d" % len(claimed))


def piece_path(pc):
    p = os.path.join(ROOT, moved.get(pc.dst, pc.dst))
    return p if os.path.isfile(p) else None


# ------------------------------------------------------------------------------------------------ capture times
cache_path = os.path.join(A.outdir, "piece_times.json")
try:
    TC = json.load(open(cache_path))
except (OSError, ValueError):
    TC = {}
DT = re.compile(rb"((?:19|20)\d\d):([01]\d):([0-3]\d) ([0-2]\d):([0-5]\d):([0-5]\d)")
MAC = 2082844800


def wall(m):
    y, mo, d, hh, mi, ss = (int(x) for x in m.groups())
    try:
        return int(time.mktime((y, mo, d, hh, mi, ss, 0, 0, -1)))
    except (OverflowError, ValueError):
        return None


def iso_times(path):
    moov, _ = mp4lib.read_moov(path)
    if moov is None:
        return None
    i = moov.find(b"mvhd")
    if i < 0:
        return None
    if moov[i + 4] == 1:
        ct = struct.unpack_from(">Q", moov, i + 8)[0]; ts = struct.unpack_from(">I", moov, i + 24)[0]
        du = struct.unpack_from(">Q", moov, i + 28)[0]
    else:
        ct = struct.unpack_from(">I", moov, i + 8)[0]; ts = struct.unpack_from(">I", moov, i + 16)[0]
        du = struct.unpack_from(">I", moov, i + 20)[0]
    if ct <= MAC:
        return None
    r = {"start": ct - MAC, "dur": round(du / ts, 2) if ts else 0}
    r["end"] = int(round(r["start"] + r["dur"]))
    try:
        v = [t for t in mp4lib.tracks(moov) if t.handler == "vide"]
        if v:
            tk = mp4lib.find(moov, v[0].pos + 8, v[0].pos + v[0].size, [b"tkhd"])
            b = tk[0] + tk[1]; o = b + (88 if moov[b] == 1 else 76)
            r["wh"] = [struct.unpack_from(">I", moov, o)[0] >> 16, struct.unpack_from(">I", moov, o + 4)[0] >> 16]
    except Exception:
        pass
    return r


def jpeg_wh(b):
    p = 2
    while p + 9 < len(b):
        if b[p] != 0xFF:
            return None
        m = b[p + 1]; n = struct.unpack_from(">H", b, p + 2)[0]
        if m in (0xC0, 0xC1, 0xC2):
            return [struct.unpack_from(">H", b, p + 7)[0], struct.unpack_from(">H", b, p + 5)[0]]
        p += 2 + n
    return None


def exif_time(path, cls):
    with open(path, "rb") as f:
        b = f.read(1 << 20 if cls == "jpeg" else 262144)
    m = DT.search(b)
    t = wall(m) if m else None
    if not t:
        return None
    r = {"start": t, "end": t, "dur": 0}
    if cls == "jpeg" and b[:2] == b"\xff\xd8":
        wh = jpeg_wh(b)
        if wh:
            r["wh"] = wh
    return r


def times_of(pc):
    if pc.dst in TC:
        return TC[pc.dst]
    p = piece_path(pc); r = None
    try:
        if p and pc.cls == "video":
            r = iso_times(p)
        elif p and pc.cls in ("cr3", "jpeg", "tiff", "raf"):
            r = exif_time(p, pc.cls)
    except Exception:
        r = None
    TC[pc.dst] = r
    return r


def usable(pc):
    return pc.status == "OK" and pc.complete and pc.dst not in claimed


# ------------------------------------------------------------------------------------------------ indexes
by_cls = collections.defaultdict(list)
twins = collections.defaultdict(list)
r3d_names = collections.defaultdict(list)
for pc in pieces.values():
    if pc.kind in ("named", "named_frag"):
        if pc.orig:
            twins[pc.orig.rsplit("/", 1)[-1].lower()].append(pc)
    elif pc.cls == "r3d":
        if pc.hint:
            r3d_names[pc.hint.upper()].append(pc)
    elif pc.cls:
        by_cls[pc.cls].append(pc)

gfiles = collections.defaultdict(list)
with open(A.files, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    for line in f:
        d = dict(zip(h, line.rstrip("\n").split("\t")))
        gfiles[int(d["group"])].append(dict(idx=int(d["idx_in_group"]), mtime=int(d["mtime"]), ctime=int(d["ctime"]),
                                            path=unesc(d["path"])))
groups = []
with open(A.groups, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    for gi, line in enumerate(f, 1):
        d = dict(zip(h, line.rstrip("\n").split("\t")))
        d["gid"] = gi; d["entries"] = sorted(gfiles.get(gi, []), key=lambda q: q["idx"])
        groups.append(d)
log("groups: %d, entries: %d" % (len(groups), sum(len(g["entries"]) for g in groups)))
# where each 0-byte file is in the mirror (the copy manifest's dst_relpath)
mirror_of = {}
want_norm = {norm(e["path"]) for g in groups for e in g["entries"]}
with open(A.copy_manifest, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    iP, iD = h.index("relpath"), h.index("dst_relpath")
    for line in f:
        p = line.rstrip("\n").split("\t")
        k = norm(p[iP])
        if k in want_norm:
            mirror_of[k] = p[iD] or p[iP]
log("mirror paths found for %d of %d entries" % (len(mirror_of), len(want_norm)))


def mirror_path(path):
    return mirror_of.get(norm(path), path.translate(SFM))


def plausible(off):
    if abs(off) > 14 * 3600 + TOL:
        return None
    m = int(round(off / 900.0))
    return m * 900 if abs(off - m * 900) <= TOL else None


plan = open(os.path.join(A.outdir, "restore2_plan.tsv"), "w", encoding="utf-8", errors="surrogateescape")
plan.write("group\tidx\tmethod\tstatus\tentry_time\tpiece_time\tdelta_s\tpiece_cluster\tpiece_kind\tpiece_class\tbytes\tpixels\tsha256\tpiece\trestored\tpath\tnotes\n")
gsum = open(os.path.join(A.outdir, "restore2_groups.tsv"), "w", encoding="utf-8", errors="surrogateescape")
gsum.write("group\tdir\tentries\tmedia\talready\ttwin\tname\ttime\tambiguous\tincomplete\tunmatched\tfields\toffset_s\tsupport\n")
mv = None
if A.apply:
    mv = open(moves_path, "a", encoding="utf-8", errors="surrogateescape")
    if mv.tell() == 0:
        mv.write("time\tfrom\tto\tbytes\tsha256\tmethod\n")
TOT = collections.Counter()
fmt = lambda t: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) if t else ""


def set_times(dst, mtime, ctime):
    try:
        if ctime and 0 < ctime < time.time():
            os.utime(dst, (ctime, ctime))
        if mtime and mtime > 0:
            os.utime(dst, (mtime, mtime))
    except OSError:
        pass


def do_move(pc, rel, mtime, ctime, how):
    src = piece_path(pc)
    dst = os.path.abspath(os.path.join(ROOT, "restored", rel))
    if src is None:
        return None, "piece not found"
    if os.path.commonpath([ROOT, dst]) != ROOT:
        return None, "path escapes the recovery folder"
    if os.path.lexists(dst):
        return None, "a restored file with this name exists already"
    if os.path.getsize(src) != pc.bytes:
        return None, "piece size differs from the manifest"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.rename(src, dst)
    set_times(dst, mtime, ctime)
    mv.write("%s\t%s\t%s\t%d\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), esc(os.path.relpath(src, ROOT)),
                                           esc(os.path.relpath(dst, ROOT)), pc.bytes, pc.sha, how)); mv.flush()
    moved[pc.dst] = os.path.relpath(dst, ROOT)
    return dst, ""


for g in groups:
    if A.group and g["gid"] not in A.group:
        continue
    ents = g["entries"]; n = len(ents)
    ecls = [entry_class(e["path"]) for e in ents]
    media = [i for i in range(n) if ecls[i]]
    if not media:
        continue
    cnt = collections.Counter(); match = {}; amb = {}; already = set()
    for i in media:
        if os.path.lexists(os.path.join(ROOT, "restored", mirror_path(ents[i]["path"]))):
            already.add(i)
    todo = [i for i in media if i not in already]
    # 1. deleted twins (same name, same modification time)
    for i in todo:
        e = ents[i]; base = e["path"].rsplit("/", 1)[-1].lower()
        c = [pc for pc in twins.get(base, []) if usable(pc) and pc.exact and abs(pc.mtime - e["mtime"]) <= TOL]
        if len(c) > 1:
            same_dir = [pc for pc in c if pc.orig.rsplit("/", 1)[0] == e["path"].rsplit("/", 1)[0]]
            c = same_dir or c
        if len(c) == 1 or (c and len(set(pc.sha for pc in c)) == 1):
            match[i] = (c[0], "deleted twin", None, "")
        elif c:
            amb[i] = "%d deleted twins differ" % len(c)
    # 2. RED chunks that name themselves
    for i in todo:
        if i in match or ecls[i] != "r3d":
            continue
        c = [pc for pc in r3d_names.get(ents[i]["path"].rsplit("/", 1)[-1].upper(), []) if pc.dst not in claimed]
        if len(c) == 1:
            match[i] = (c[0], "embedded name", None, "")
        elif len(c) > 1:
            amb[i] = "%d pieces carry this name" % len(c)
    # 3. capture times
    rest = [i for i in todo if i not in match and i not in amb and ecls[i] != "r3d"]
    best = (None, None, 0, 0)
    if rest:
        ts = [t for i in rest for t in (ents[i]["mtime"], ents[i]["ctime"]) if t > 0]
        cand = {}
        if ts:
            tmin, tmax = min(ts) - 16 * 3600, max(ts) + 16 * 3600
            for c in set(ecls[i] for i in rest):
                lst = []
                for pc in by_cls.get(c, []):
                    if not usable(pc):
                        continue
                    tt = times_of(pc)
                    if tt and tmin <= tt["start"] <= tmax:
                        lst.append((pc, tt))
                if c == "video":        # a low-resolution proxy with the same times as a bigger video is not the camera file
                    lst = [(pc, tt) for pc, tt in lst
                           if not any(q is not pc and abs(t2["start"] - tt["start"]) <= 1 and abs(t2["dur"] - tt["dur"]) <= 1
                                      and (t2.get("wh") or [0, 0])[0] > (tt.get("wh") or [0, 0])[0] for q, t2 in lst)]
                cand[c] = lst
        for ef, pf in (("ctime", "start"), ("mtime", "end"), ("mtime", "start"), ("ctime", "end")):
            sup = collections.defaultdict(set)
            for i in rest:
                te = ents[i][ef]
                if te <= 0:
                    continue
                for pc, tt in cand.get(ecls[i], []):
                    off = plausible(te - tt[pf])
                    if off is not None:
                        sup[off].add(i)
            for off, s in sup.items():
                if best[0] is None or (len(s), -abs(off)) > (best[2], -abs(best[3])):
                    best = (ef, pf, len(s), off)
        ef, pf, support, off = best
        if ef:
            for i in rest:
                te = ents[i][ef]
                fit = [(pc, tt) for pc, tt in cand.get(ecls[i], []) if te > 0 and abs(te - tt[pf] - off) <= TOL]
                if len(fit) != 1:
                    if len(fit) > 1:
                        amb[i] = "%d pieces fit the time" % len(fit)
                    continue
                pc, tt = fit[0]
                rivals = [j for j in rest if j != i and ecls[j] == ecls[i] and ents[j][ef] > 0
                          and abs(ents[j][ef] - tt[pf] - off) <= TOL]
                if rivals:
                    amb[i] = "the piece fits %d other entries" % len(rivals)
                    continue
                dual = ecls[i] == "video" and ents[i]["ctime"] > 0 and ents[i]["mtime"] > 0 and \
                    abs(ents[i]["ctime"] - tt["start"] - off) <= TOL and abs(ents[i]["mtime"] - tt["end"] - off) <= TOL
                if support >= A.min_support or dual:
                    match[i] = (pc, "capture time", tt, "start+end" if dual else "")
            # shots within the same 2 seconds: if a cluster of such entries and the pieces that fit them are equally
            # many, and pairing them in order (entries by time and name = camera counter, pieces by time and place on
            # the disk = copy order) makes every pair fit, the order decides
            if support >= A.min_support:
                used_now = {m[0].dst for m in match.values()}
                for c in set(ecls[i] for i in rest):
                    amb_c = [i for i in rest if ecls[i] == c and i in amb and i not in match]
                    if not amb_c:
                        continue
                    fits = {i: [(pc, tt) for pc, tt in cand.get(c, []) if pc.dst not in used_now and ents[i][ef] > 0
                                and abs(ents[i][ef] - tt[pf] - off) <= TOL] for i in amb_c}
                    parent = {}

                    def root(x):
                        while parent.setdefault(x, x) != x:
                            x = parent[x]
                        return x
                    for i, lst in fits.items():
                        for pc, tt in lst:
                            parent[root(("e", i))] = root(("p", pc.dst))
                    comps = collections.defaultdict(lambda: [set(), {}])
                    for i, lst in fits.items():
                        comps[root(("e", i))][0].add(i)
                        for pc, tt in lst:
                            comps[root(("e", i))][1][pc.dst] = (pc, tt)
                    for es, ps in comps.values():
                        if len(es) < 2 or len(es) != len(ps):
                            continue
                        el = sorted(es, key=lambda i: (ents[i][ef], ents[i]["path"]))
                        pl = sorted(ps.values(), key=lambda q: (q[1][pf], q[0].first))
                        if all(abs(ents[i][ef] - tt[pf] - off) <= TOL for i, (pc, tt) in zip(el, pl)):
                            for i, (pc, tt) in zip(el, pl):
                                match[i] = (pc, "capture time", tt, "order within %d shots in the same 2 s" % len(el))
                                amb.pop(i, None)
    ef, pf, support, off = best
    # 4. plan (and move)
    seen = set()
    for i in media:
        e = ents[i]
        if i in already:
            cnt["already"] += 1; TOT["ALREADY_RESTORED"] += 1
            plan.write("%d\t%d\t-\tALREADY_RESTORED\t\t\t\t\t\t%s\t\t\t\t\t\t%s\t\n" % (g["gid"], i, ecls[i], esc(mirror_path(e["path"]))))
            continue
        if i not in match:
            st = "AMBIGUOUS" if i in amb else "NO_MATCH"
            cnt["ambiguous" if i in amb else "unmatched"] += 1; TOT[st] += 1
            plan.write("%d\t%d\t-\t%s\t%s\t\t\t\t\t%s\t\t\t\t\t\t%s\t%s\n" % (g["gid"], i, st, fmt(e["mtime"]),
                                                                       ecls[i], esc(mirror_path(e["path"])), esc(amb.get(i, ""))))
            continue
        pc, how, tt, note = match[i]
        if pc.dst in seen:
            cnt["ambiguous"] += 1; TOT["AMBIGUOUS"] += 1
            plan.write("%d\t%d\t%s\tAMBIGUOUS\t\t\t\t\t\t%s\t\t\t\t%s\t\t%s\tpiece chosen twice\n" % (
                g["gid"], i, how, ecls[i], esc(pc.dst), esc(mirror_path(e["path"]))))
            continue
        seen.add(pc.dst)
        status = "PLANNED"; rest_to = ""
        if pc.status != "OK" or not pc.complete:
            status = "INCOMPLETE_PIECE"; note = (note + " " + pc.notes[:120]).strip(); cnt["incomplete"] += 1
        elif piece_path(pc) is None:
            status = "PIECE_NOT_ON_DISK"
        elif A.apply:
            dst, err = do_move(pc, mirror_path(e["path"]), e["mtime"], e["ctime"], how)
            status = "APPLIED" if dst else "NOT_MOVED"; note = (note + " " + err).strip()
            rest_to = os.path.relpath(dst, ROOT) if dst else ""
        if status in ("PLANNED", "APPLIED"):
            claimed.add(pc.dst)
            cnt[{"deleted twin": "twin", "embedded name": "name", "capture time": "time"}[how]] += 1
        TOT[status] += 1; TOT[status + "_GB"] += pc.bytes / 1e9; TOT[how] += 1
        pt = tt[pf] if tt else None; et = e[ef] if tt else e["mtime"]
        wh = "x".join(map(str, tt.get("wh", []))) if tt else ""
        if tt and tt.get("dur"):
            note = ("%.1f s; %s" % (tt["dur"], note)).rstrip("; ")
        plan.write("%d\t%d\t%s\t%s\t%s\t%s\t%s\t%d\t%s\t%s\t%d\t%s\t%s\t%s\t%s\t%s\t%s\n" % (
            g["gid"], i, how, status, fmt(et), fmt(pt), (et - pt) if pt else "", pc.first, pc.kind, pc.cls or "",
            pc.bytes, wh, pc.sha, esc(moved.get(pc.dst, pc.dst)), esc(rest_to), esc(mirror_path(e["path"])), esc(note)))
    gsum.write("%d\t%s\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%s\t%s\t%d\n" % (
        g["gid"], esc(unesc(g["dir"])), n, len(media), cnt["already"], cnt["twin"], cnt["name"], cnt["time"],
        cnt["ambiguous"], cnt["incomplete"], cnt["unmatched"], "%s/%s" % (ef, pf) if ef else "", off if ef else "", support))
    plan.flush(); gsum.flush()
    if cnt["twin"] + cnt["name"] + cnt["time"] or len(media) >= 20:
        log("group %d %s: media %d  already %d  twin %d  name %d  time %d  ambiguous %d  unmatched %d  (offset %s via %s/%s, support %d)" % (
            g["gid"], unesc(g["dir"])[:60], len(media), cnt["already"], cnt["twin"], cnt["name"], cnt["time"],
            cnt["ambiguous"], cnt["unmatched"], off, ef, pf, support))
    json.dump(TC, open(cache_path + ".tmp", "w")); os.replace(cache_path + ".tmp", cache_path)
log("TOTAL " + json.dumps({k: (round(v, 1) if isinstance(v, float) else v) for k, v in TOT.items()}))
