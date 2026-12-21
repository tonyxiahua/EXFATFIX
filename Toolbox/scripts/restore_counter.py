#!/usr/bin/python3
"""
restore_counter.py - phase 2c: settle the 0-byte photos that restore2.py left AMBIGUOUS (several shots in the same
second fit the time) with the camera's own shot counter.

  restore_counter.py MANIFEST.tsv ZERO_FILES.tsv RESTORE2_DIR RECOVERED_ROOT OUT_DIR
                     [--extra-moves TSV ...] [--group N ...] [--min-proven 20] [--apply]

Every camera writes a running counter into each photo (Canon: ShutterCount, Nikon: FileNumber / ShutterCount,
Fujifilm: ImageCount), and the file number in the name (0J8A0123, DSC_0001, DSCF0001) runs with it.
For each folder (restore2 group) the photos restore2 already PROVED (by time, one-to-one) give the relation
counter - file number = k.  A counter is used for the folder only if it is the same k for ALL proven photos of the
folder (at least --min-proven of them, one camera serial number), so the relation is checked, not assumed.
An AMBIGUOUS entry then gets the piece that
    * fits its time exactly as restore2 requires (same class, same folder time offset, +-2 s),
    * comes from the same camera (serial number), and
    * carries counter == file number + k;
only if exactly one such piece exists (or all such pieces are byte-identical).
With --apply the piece is renamed (same disk) to RECOVERED_ROOT/restored/<mirror path> with the entry's dates;
OUT_DIR/restore_counter_moves.tsv records every move (same format as restore2_moves.tsv).
Nothing is read from or written to the source volume.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, re, json, time, argparse, collections, subprocess, tempfile

ap = argparse.ArgumentParser()
for x in ("manifest", "files", "r2dir", "root", "outdir"):
    ap.add_argument(x)
ap.add_argument("--extra-moves", action="append", default=[])
ap.add_argument("--group", type=int, action="append", default=[])
ap.add_argument("--min-proven", type=int, default=20)
ap.add_argument("--apply", action="store_true")
A = ap.parse_args()
ROOT = os.path.realpath(A.root)
if RP.on_source(ROOT):
    sys.exit("refusing: RECOVERED_ROOT is on the source volume")
os.makedirs(A.outdir, exist_ok=True)
EXIFTOOL = RP.tool("exiftool")
TOL = 2
t0 = time.time()


def log(m):
    print("%7.1fs %s" % (time.time() - t0, m), flush=True)


def unesc(s):
    return s.replace("\\t", "\t").replace("\\n", "\n").replace("\\\\", "\\")


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")


CLS = {"cr3": "cr3", "jpg": "jpeg", "jpeg": "jpeg", "raf": "raf"}
for e in ("arw", "nef", "dng", "cr2", "tif", "tiff", "pef", "orf", "rw2"):
    CLS[e] = "tiff"


def ext_of(name):
    b = name.rsplit("/", 1)[-1]
    return b.rsplit(".", 1)[-1].lower() if "." in b else ""


def piece_class(typ, dst):
    if typ in ("isobmff", "qt"):
        return "cr3" if ext_of(dst) == "cr3" else None
    return {"jpeg": "jpeg", "tiff": "tiff", "raf": "raf"}.get(typ)


# ---------------------------------------------------------------------------------------------------- pieces
Piece = collections.namedtuple("Piece", "status kind first bytes sha typ complete dst cls")
pieces = {}
with open(A.manifest, encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if len(p) < 16 or p[1] not in ("carved", "chain") or not p[13]:
            continue                                    # restore2 matched times only against these kinds
        dst = unesc(p[13]); c = piece_class(p[7], dst)
        if c:
            pieces[dst] = Piece(p[0], p[1], int(p[3]), int(p[5]), p[6], p[7], p[9] == "1", dst, c)
log("photo pieces: %d" % len(pieces))

claimed = set()
own_moves = os.path.join(A.outdir, "restore_counter_moves.tsv")
for path in A.extra_moves + [os.path.join(A.r2dir, "restore2_moves.tsv"), own_moves]:
    if not os.path.exists(path):
        continue
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        h = f.readline().rstrip("\n").split("\t")
        if "from" in h:
            a = h.index("from")
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) > a:
                    claimed.add(unesc(p[a]))
        elif "parts" in h:
            ip = h.index("parts")
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) > ip:
                    for part in p[ip].split(";"):
                        part = part.split("@")[0]
                        if part.startswith(ROOT + "/"):
                            claimed.add(os.path.relpath(part, ROOT))
log("pieces already used: %d" % len(claimed))


def usable(pc):
    return pc.status == "OK" and pc.complete and pc.dst not in claimed and os.path.isfile(os.path.join(ROOT, pc.dst))


TC = json.load(open(os.path.join(A.r2dir, "piece_times.json")))

# ---------------------------------------------------------------------------------------------------- entries
ents = {}
with open(A.files, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    for line in f:
        d = dict(zip(h, line.rstrip("\n").split("\t")))
        ents[(int(d["group"]), int(d["idx_in_group"]))] = dict(mtime=int(d["mtime"]), ctime=int(d["ctime"]))
gfield = {}
with open(os.path.join(A.r2dir, "restore2_groups.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    for line in f:
        d = dict(zip(h, line.rstrip("\n").split("\t")))
        if d.get("fields"):
            ef, pf = d["fields"].split("/")
            gfield[int(d["group"])] = (ef, pf, int(d["offset_s"]))
rows = collections.defaultdict(list)
with open(os.path.join(A.r2dir, "restore2_plan.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    for line in f:
        d = dict(zip(h, line.rstrip("\n").split("\t")))
        d["path"] = unesc(d["path"]); d["group"] = int(d["group"]); d["idx"] = int(d["idx"])
        rows[d["group"]].append(d)

NUM = re.compile(r"(\d+)$")


def filenum(path):
    m = NUM.search(path.rsplit("/", 1)[-1].rsplit(".", 1)[0])
    return int(m.group(1)) if m else None


KEYS = ("FileNumber", "ShutterCount", "ImageCount")


def exif(paths):
    """exiftool on many files at once -> {path: {tag: value}}"""
    out = {}
    paths = list(paths)
    for k in range(0, len(paths), 500):
        with tempfile.NamedTemporaryFile("w", suffix=".args", delete=False, encoding="utf-8",
                                         errors="surrogateescape") as af:
            af.write("\n".join(paths[k:k + 500]) + "\n")
        r = subprocess.run([EXIFTOOL, "-charset", "filename=utf8", "-json", "-n", "-SerialNumber", "-Model"] +
                           ["-" + x for x in KEYS] + ["-@", af.name], capture_output=True, text=True,
                           errors="surrogateescape")
        os.unlink(af.name)
        try:
            for d in json.loads(r.stdout or "[]"):
                out[d["SourceFile"]] = d
        except ValueError:
            pass
    return out


def set_times(dst, mtime, ctime):
    try:
        if ctime and 0 < ctime < time.time():
            os.utime(dst, (ctime, ctime))
        if mtime and mtime > 0:
            os.utime(dst, (mtime, mtime))
    except OSError:
        pass


plan = open(os.path.join(A.outdir, "restore_counter_plan.tsv"), "w", encoding="utf-8", errors="surrogateescape")
plan.write("group\tidx\tstatus\tcounter\tk\texpected\tcandidates\tpiece\tbytes\tsha256\tpath\tnotes\n")
mv = None
if A.apply:
    mv = open(own_moves, "a", encoding="utf-8", errors="surrogateescape")
    if mv.tell() == 0:
        mv.write("time\tfrom\tto\tbytes\tsha256\tmethod\n")
TOT = collections.Counter()
gsum = []
for g in sorted(rows):
    if A.group and g not in A.group:
        continue
    amb = [d for d in rows[g] if d["status"] == "AMBIGUOUS" and CLS.get(ext_of(d["path"]))]
    if not amb or g not in gfield:
        continue
    ef, pf, off = gfield[g]
    proven = [d for d in rows[g] if d["status"] in ("APPLIED", "ALREADY_RESTORED") and CLS.get(ext_of(d["path"]))]
    ppath = {os.path.join(ROOT, "restored", d["path"]): d for d in proven}
    ppath = {p: d for p, d in ppath.items() if os.path.isfile(p)}
    # candidate pieces per ambiguous entry: exactly the time test restore2 used
    cands = {}
    for d in amb:
        e = ents[(g, d["idx"])]; te = e[ef]; c = CLS[ext_of(d["path"])]
        cands[d["idx"]] = [pc for pc in pieces.values() if pc.cls == c and TC.get(pc.dst) and te > 0
                           and abs(te - TC[pc.dst][pf] - off) <= TOL and usable(pc)]
    allc = {pc.dst: pc for lst in cands.values() for pc in lst}
    meta = exif(list(ppath) + [os.path.join(ROOT, x) for x in allc])
    # which counter holds for every proven photo of the folder, with one k and one camera
    serials = collections.Counter(str(meta.get(p, {}).get("SerialNumber", "")) for p in ppath)
    serial = serials.most_common(1)[0][0] if serials else ""
    key = k = None; why = []
    for kk in KEYS:
        ks = collections.Counter()
        for p, d in ppath.items():
            v = meta.get(p, {}).get(kk); n = filenum(d["path"])
            if isinstance(v, int) and n is not None:
                ks[v - n] += 1
        if not ks:
            continue
        if len(ks) == 1 and sum(ks.values()) >= A.min_proven and len(ppath) == sum(ks.values()) and len(serials) == 1:
            key, k = kk, next(iter(ks)); break
        why.append("%s: %d proven, k values %s" % (kk, sum(ks.values()), dict(ks.most_common(3))))
    cnt = collections.Counter()
    for d in amb:
        i = d["idx"]; n = filenum(d["path"]); lst = cands[i]; st = ""; pc = None; note = ""
        if key is None:
            st = "NO_RELIABLE_COUNTER"; note = "; ".join(why) or "proven photos carry no counter"
        else:
            exp = n + k
            hit = [q for q in lst if meta.get(os.path.join(ROOT, q.dst), {}).get(key) == exp
                   and str(meta.get(os.path.join(ROOT, q.dst), {}).get("SerialNumber", "")) == serial]
            if not hit:
                st = "NO_PIECE_WITH_COUNTER"; note = "counters of the %d pieces that fit the time: %s" % (
                    len(lst), sorted(meta.get(os.path.join(ROOT, q.dst), {}).get(key, -1) for q in lst))
            elif len(set(q.sha for q in hit)) > 1:
                st = "STILL_AMBIGUOUS"; note = "%d different pieces carry counter %d" % (len(hit), exp)
            else:
                pc = hit[0]; st = "MATCHED"
        if pc is not None and A.apply:
            src = os.path.join(ROOT, pc.dst); dst = os.path.abspath(os.path.join(ROOT, "restored", d["path"]))
            if os.path.commonpath([ROOT, dst]) != ROOT:
                st = "NOT_MOVED"; note = "path escapes the recovery folder"
            elif os.path.lexists(dst):
                st = "NOT_MOVED"; note = "a restored file with this name exists already"
            elif os.path.getsize(src) != pc.bytes:
                st = "NOT_MOVED"; note = "piece size differs from the manifest"
            else:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                os.rename(src, dst)
                e = ents[(g, i)]; set_times(dst, e["mtime"], e["ctime"])
                mv.write("%s\t%s\t%s\t%d\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), esc(pc.dst),
                                                       esc(os.path.relpath(dst, ROOT)), pc.bytes, pc.sha,
                                                       "camera counter")); mv.flush()
                claimed.add(pc.dst); st = "APPLIED"
        cnt[st] += 1; TOT[st] += 1
        if pc is not None:
            TOT[st + "_bytes"] += pc.bytes
        plan.write("%d\t%d\t%s\t%s\t%s\t%s\t%d\t%s\t%s\t%s\t%s\t%s\n" % (
            g, i, st, key or "", "" if k is None else k, "" if key is None else n + k, len(lst),
            esc(pc.dst) if pc else "", pc.bytes if pc else "", pc.sha if pc else "", esc(d["path"]), esc(note)))
    plan.flush()
    log("group %d %s: ambiguous %d, proven %d, serial %s, counter %s k=%s -> %s" % (
        g, amb[0]["path"].rsplit("/", 1)[0][:50], len(amb), len(ppath), serial, key, k, dict(cnt)))
log("TOTAL " + json.dumps(dict(TOT)))
