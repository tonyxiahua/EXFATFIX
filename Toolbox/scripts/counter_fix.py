#!/usr/bin/python3
"""
counter_fix.py - give every 0-byte photo of a folder the shot that the camera's own counter says is its own, and correct
the photos that restore2.py placed by capture time onto the wrong shot of a burst.

  counter_fix.py MANIFEST.tsv ZERO_FILES.tsv RESTORE2_DIR COUNTER_CHECK.tsv RECOVERED_ROOT MIRROR_ROOT OUT_DIR
                 [--group N ...] [--extra-moves TSV ...] [--apply]

The rule, per folder and camera (serial number):
    Nikon:            FileNumber (inside the photo)            == file number in the name
    Canon, Fujifilm:  counter (ShutterCount / ImageCount)       == file number + K - V(file number)
where V(n) = how many files of the same camera numbering BELOW n in the folder are not photos (video clips take a file
number but no shutter count).  K is not assumed: the restored photos of the folder give k = counter - n + V(n) each;
along the file numbers these form runs.  A run of at least 4 file numbers is trusted.  A photo gets the K of the
trusted run it lies in, or of the trusted runs on both sides when they agree; otherwise it is left alone.
Shorter runs between agreeing runs are photos that got another shot's content.
Contents considered: the photos already restored for the folder, and the unused pieces (carved / chain, complete)
of the same type whose capture time lies within +-60 s of an entry of the folder (with the folder's time offset).
A photo gets a content only if exactly one content (or byte-identical ones) carries the right counter and serial.
With --apply: contents that are in the wrong place go to a holding folder first, then every content is renamed to
RECOVERED_ROOT/restored/<mirror path> with the entry's dates; contents no photo of the folder wants end in
RECOVERED_ROOT/unassigned_by_counter/<folder>/.  OUT_DIR/counter_fix_moves.tsv records every rename (same columns as
restore2_moves.tsv).  Only renames on the rescue disk; nothing is read from or written to the source volume.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, re, json, time, argparse, collections, subprocess, tempfile, uuid

ap = argparse.ArgumentParser()
for x in ("manifest", "files", "r2dir", "check", "root", "mirror", "outdir"):
    ap.add_argument(x)
ap.add_argument("--group", type=int, action="append", default=[])
ap.add_argument("--extra-moves", action="append", default=[])
ap.add_argument("--window", type=int, default=60)
ap.add_argument("--apply", action="store_true")
A = ap.parse_args()
ROOT = os.path.realpath(A.root); MIR = os.path.realpath(A.mirror)
for p in (ROOT, MIR, os.path.realpath(A.outdir)):
    if RP.on_source(p):
        sys.exit("refusing: %s is on the source volume" % p)
os.makedirs(A.outdir, exist_ok=True)
EXIFTOOL = RP.tool("exiftool")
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
NAME = re.compile(r"^(.*?)(\d+)\.([A-Za-z0-9]+)$")


def split_name(path):
    m = NAME.match(path.rsplit("/", 1)[-1])
    return (m.group(1), int(m.group(2)), m.group(3).lower()) if m else (None, None, None)


def piece_class(typ, dst):
    ext = dst.rsplit(".", 1)[-1].lower() if "." in dst else ""
    if typ in ("isobmff", "qt"):
        return "cr3" if ext == "cr3" else None
    return {"jpeg": "jpeg", "tiff": "tiff", "raf": "raf"}.get(typ)


# ---------------------------------------------------------------------------------------------------- inputs
Piece = collections.namedtuple("Piece", "status kind first bytes sha typ complete dst cls")
pieces = {}
with open(A.manifest, encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if len(p) < 16 or p[1] not in ("carved", "chain") or not p[13]:
            continue
        dst = unesc(p[13]); c = piece_class(p[7], dst)
        if c:
            pieces[dst] = Piece(p[0], p[1], int(p[3]), int(p[5]), p[6], p[7], p[9] == "1", dst, c)
claimed = set(); sha_of_restored = {}
own_moves = os.path.join(A.outdir, "counter_fix_moves.tsv")
for path in A.extra_moves + [os.path.join(A.r2dir, "restore2_moves.tsv"), own_moves]:
    if not os.path.exists(path):
        continue
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        h = f.readline().rstrip("\n").split("\t")
        if "from" in h:
            a, b = h.index("from"), h.index("to"); s = h.index("sha256") if "sha256" in h else None
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) > max(a, b):
                    claimed.add(unesc(p[a]))
                    if s is not None and len(p) > s:
                        sha_of_restored[unesc(p[b])] = p[s]
        elif "parts" in h:
            ip = h.index("parts")
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) > ip:
                    for part in p[ip].split(";"):
                        part = part.split("@")[0]
                        if part.startswith(ROOT + "/"):
                            claimed.add(os.path.relpath(part, ROOT))
TC = json.load(open(os.path.join(A.r2dir, "piece_times.json")))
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
chk = {}
with open(A.check, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    for line in f:
        d = dict(zip(h, line.rstrip("\n").split("\t")))
        chk[d["path"]] = d
SHOT = re.compile(r"(\d{4}):(\d\d):(\d\d) (\d\d):(\d\d):(\d\d)")


def shot_epoch(s):
    m = SHOT.match(s or "")
    if not m:
        return None
    try:
        return time.mktime(tuple(int(x) for x in m.groups()) + (0, 0, -1))
    except (OverflowError, ValueError):
        return None


# proven counters: photos restored as a deleted twin (same name and date), or lying in a long consistent run.
# The RAW and the JPEG of one shot carry the same counter, so a proven one tells the counter of its partner.
ANCHOR = collections.defaultdict(list)
for d in chk.values():
    if d["key"] and d["counter"] and (d["method"] == "deleted twin" or d["verdict"] == "OK"):
        pre, n, ext = split_name(d["path"]); t = shot_epoch(d["shot"])
        if pre is not None and t:
            ANCHOR[(d["serial"], d["key"], pre, n)].append((int(d["counter"]), t))


def exif(paths):
    out = {}
    paths = list(paths)
    for k in range(0, len(paths), 400):
        with tempfile.NamedTemporaryFile("w", suffix=".args", delete=False, encoding="utf-8",
                                         errors="surrogateescape") as af:
            af.write("\n".join(paths[k:k + 400]) + "\n")
        r = subprocess.run([EXIFTOOL, "-charset", "filename=utf8", "-json", "-n", "-Make", "-SerialNumber",
                            "-FileNumber", "-ShutterCount", "-ImageCount", "-@", af.name],
                           capture_output=True, text=True, errors="surrogateescape")
        os.unlink(af.name)
        try:
            for d in json.loads(r.stdout or "[]"):
                out[d["SourceFile"]] = d
        except ValueError:
            pass
    return out


def counter_of(m, key):
    v = m.get(key)
    return v if isinstance(v, int) else None


def set_times(dst, mtime, ctime):
    try:
        if ctime and 0 < ctime < time.time():
            os.utime(dst, (ctime, ctime))
        if mtime and mtime > 0:
            os.utime(dst, (mtime, mtime))
    except OSError:
        pass


plan = open(os.path.join(A.outdir, "counter_fix_plan.tsv"), "w", encoding="utf-8", errors="surrogateescape")
plan.write("group\tidx\tpath\tn\tbefore\tafter\tK\texpected\thad\tnew_source\tnotes\n")
mv = None
if A.apply:
    mv = open(own_moves, "a", encoding="utf-8", errors="surrogateescape")
    if mv.tell() == 0:
        mv.write("time\tfrom\tto\tbytes\tsha256\tmethod\n")


def rename(src_rel, dst_rel, nbytes, sha, how, times=None):
    src = os.path.join(ROOT, src_rel); dst = os.path.abspath(os.path.join(ROOT, dst_rel))
    if os.path.commonpath([ROOT, dst]) != ROOT:
        raise OSError("path escapes the recovery folder: " + dst_rel)
    if os.path.lexists(dst):
        raise OSError("exists already: " + dst_rel)
    if os.path.getsize(src) != nbytes:
        raise OSError("size differs: " + src_rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.rename(src, dst)
    if times:
        set_times(dst, *times)
    mv.write("%s\t%s\t%s\t%d\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), esc(src_rel), esc(dst_rel), nbytes,
                                           sha, how)); mv.flush()


TOT = collections.Counter()
for g in sorted(rows):
    if A.group and g not in A.group:
        continue
    photo = [d for d in rows[g] if CLS.get(split_name(d["path"])[2] or "")]
    if not photo or g not in gfield:
        continue
    restored_rows = [d for d in photo if d["status"] in ("APPLIED", "ALREADY_RESTORED")]
    todo_rows = [d for d in photo if d["status"] in ("AMBIGUOUS", "NO_MATCH")]
    cks = [chk[d["path"]] for d in restored_rows if d["path"] in chk and chk[d["path"]]["key"]]
    if not cks:
        continue
    serial, key = collections.Counter((c["serial"], c["key"]) for c in cks).most_common(1)[0][0]
    bad_now = [c for c in cks if c["verdict"] not in ("OK", "OK_ALONE")]
    if not todo_rows and not bad_now:
        continue
    ef, pf, off = gfield[g]
    folder = photo[0]["path"].rsplit("/", 1)[0]
    prefix = collections.Counter(split_name(d["path"])[0] for d in photo).most_common(1)[0][0]
    # file numbers taken by things that are not photos (video clips etc.): in the folder of the mirror, its parent
    # folder and the parent's other subfolders (cameras' clips are often sorted into a neighbouring folder)
    nonphoto = set()
    parent = os.path.dirname(folder)
    look = {folder, parent} if parent else {folder}
    try:
        if parent:
            look |= {os.path.join(parent, x) for x in os.listdir(os.path.join(MIR, parent))
                     if os.path.isdir(os.path.join(MIR, parent, x))}
    except OSError:
        pass
    photo_nums = set()
    for dd in look:
        try:
            for nm in os.listdir(os.path.join(MIR, dd)):
                pre, n, ext = split_name(nm)
                if pre == prefix and n is not None and not nm.startswith("._"):
                    (photo_nums if CLS.get(ext) else nonphoto).add(n)
        except OSError:
            pass
    np_sorted = sorted(nonphoto)

    def V(n):
        return sum(1 for x in np_sorted if x < n) if key != "FileNumber" else 0

    def kprime(n, counter):
        return counter - n + V(n)
    # runs of k' along the file numbers, from the restored photos of this camera
    pts = sorted((int(c["n"]), kprime(int(c["n"]), int(c["counter"])))
                 for c in cks if c["serial"] == serial and c["key"] == key)
    runs = []
    for n, k in pts:
        if runs and runs[-1][2] == k:
            runs[-1][1] = n; runs[-1][3].add(n)
        else:
            runs.append([n, n, k, {n}])
    trusted = [r for r in runs if (key == "FileNumber" and r[2] == 0) or (key != "FileNumber" and len(r[3]) >= 4)]
    if key == "FileNumber":
        trusted = [[0, 10 ** 9, 0, set()]]

    def K_of(n):
        inside = [r for r in trusted if r[0] <= n <= r[1]]
        if inside:
            return inside[0][2]
        lo = [r for r in trusted if r[1] < n]; hi = [r for r in trusted if r[0] > n]
        if lo and hi and lo[-1][2] == hi[0][2]:
            return lo[-1][2]
        # before the first / after the last trusted run: only if every number in between is a photo of the folder
        # (no clip and no unknown number can have shifted the counter)
        ok = set()
        if lo and all(x in photo_nums for x in range(lo[-1][1] + 1, n)):
            ok.add(lo[-1][2])
        if hi and all(x in photo_nums for x in range(n + 1, hi[0][0])):
            ok.add(hi[0][2])
        return ok.pop() if len(ok) == 1 else None
    # contents: restored photos of the folder + unused pieces within the time window
    contents = {}            # rel path -> dict(cls, counter, serial, bytes, sha, src)
    for d in restored_rows:
        rel = os.path.join("restored", d["path"]); c = chk.get(d["path"])
        if c and os.path.isfile(os.path.join(ROOT, rel)):
            contents[rel] = dict(cls=CLS[split_name(d["path"])[2]], counter=int(c["counter"]) if c["counter"] else None,
                                 serial=c["serial"], bytes=os.path.getsize(os.path.join(ROOT, rel)),
                                 sha=sha_of_restored.get(rel, ""), src="restored", entry=d["idx"])
    tws = [ents[(g, d["idx"])][ef] for d in photo if ents[(g, d["idx"])][ef] > 0]
    want_cls = set(CLS[split_name(d["path"])[2]] for d in photo)
    pool = [pc for pc in pieces.values() if pc.cls in want_cls and pc.status == "OK" and pc.complete
            and pc.dst not in claimed and TC.get(pc.dst)
            and any(abs(te - TC[pc.dst][pf] - off) <= A.window for te in tws)
            and os.path.isfile(os.path.join(ROOT, pc.dst))]
    meta = exif([os.path.join(ROOT, pc.dst) for pc in pool])
    for pc in pool:
        m = meta.get(os.path.join(ROOT, pc.dst), {})
        contents[pc.dst] = dict(cls=pc.cls, counter=counter_of(m, key), serial=str(m.get("SerialNumber", "")),
                                bytes=pc.bytes, sha=pc.sha, src="piece", entry=None)
    # what each photo of the folder should hold
    by_sig = collections.defaultdict(list)
    for rel, c in contents.items():
        if c["counter"] is not None and c["serial"] == serial:
            by_sig[(c["cls"], c["counter"])].append(rel)
    desired = {}; notes = {}; Ks = {}
    for d in photo:
        pre, n, ext = split_name(d["path"]); c = CLS[ext]
        if pre != prefix:
            notes[d["idx"]] = "other camera numbering"; continue
        te = ents[(g, d["idx"])][ef]
        sib = sorted(set(cnt_ for cnt_, tt_ in ANCHOR.get((serial, key, pre, n), []) if te > 0 and abs(tt_ - te) < 86400))
        K = K_of(n)
        if len(sib) == 1:                       # the other file of the same shot (RAW / JPEG), proven, gives the counter
            exp = sib[0]; K = exp - n + V(n)
        elif K is None:
            Ks[d["idx"]] = None
            notes[d["idx"]] = "K unknown here (no trusted run around this number)"; continue
        else:
            exp = n + K - V(n)
        Ks[d["idx"]] = K
        hit = list(by_sig.get((c, exp), []))
        if len(hit) > 1 and (any(not contents[r]["sha"] for r in hit) or len(set(contents[r]["sha"] for r in hit)) > 1):
            notes[d["idx"]] = "%d different contents carry counter %d" % (len(hit), exp); continue
        if hit:
            hit.sort(key=lambda r: contents[r]["src"] != "restored")        # prefer the one already in place
            desired[d["idx"]] = (hit[0], exp)
        else:
            notes[d["idx"]] = "no content with counter %d" % exp
    used = collections.Counter(r for r, _ in desired.values())
    for i, (r, exp) in list(desired.items()):
        if used[r] > 1:                       # the same content wanted by two photos: do not use it
            del desired[i]; notes[i] = "content wanted twice"
    # current state, target state, moves
    cur = {}
    for d in restored_rows:
        rel = os.path.join("restored", d["path"])
        if rel in contents:
            cur[d["idx"]] = rel
    leave = {}; place = {}
    for d in photo:
        i = d["idx"]; have = cur.get(i); want = desired.get(i, (None,))[0]
        if Ks.get(i) is None:
            continue                            # cannot judge: keep what is there
        if have and have != want:
            leave[i] = have
        if want and want != have:
            place[i] = want
    holder = {rel: i for i, rel in cur.items()}
    for i, want in place.items():               # a content that moves to its own photo leaves the one holding it
        j = holder.get(want)
        if j is not None and j != i:
            leave[j] = want
    for d in photo:                             # never overwrite a file this tool does not know
        i = d["idx"]
        if i in place and i not in leave and os.path.lexists(os.path.join(ROOT, "restored", d["path"])):
            del place[i]; notes[i] = "a restored file is there that has no counter reading; left alone"
    # the plan
    cnt = collections.Counter()
    for d in photo:
        i = d["idx"]; pre, n, ext = split_name(d["path"]); have = cur.get(i)
        before = "restored(%s)" % contents[have]["counter"] if have else d["status"]
        if i in place:
            after = "FIXED" if have else "NEW"; src = place[i]
        elif i in leave:
            after = "REMOVED_WRONG"; src = ""
        elif have:
            after = "KEPT_OK" if desired.get(i, (None,))[0] == have else "KEPT_UNCHECKED"; src = ""
        else:
            after = "STILL_" + d["status"]; src = ""
        cnt[after] += 1
        K = Ks.get(i)
        plan.write("%d\t%d\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" % (
            g, i, esc(d["path"]), n, before, after, "" if K is None else K,
            "" if K is None else n + K - V(n), "" if not have else contents[have]["counter"], esc(src),
            esc(notes.get(i, ""))))
    TOT.update(cnt)
    log("group %d %s: camera %s %s, video numbers %d, runs %s -> %s" % (
        g, folder[:50], serial, key, len(nonphoto),
        " ".join("%d-%d:k%+d(%d)" % (r[0], r[1], r[2], len(r[3])) for r in runs[:12]) + (" ..." if len(runs) > 12 else ""),
        dict(cnt)))
    if not A.apply or not (leave or place):
        continue
    # 1. everything that leaves its place goes to a holding folder
    hold = os.path.join("_counter_fix_hold", "%d_%s" % (g, uuid.uuid4().hex[:8]))
    where = {}
    for i, rel in leave.items():
        c = contents[rel]; tmp = os.path.join(hold, os.path.basename(rel) + ".%s" % (c["counter"] or "x"))
        rename(rel, tmp, c["bytes"], c["sha"], "counter fix: out of the wrong place")
        where[rel] = tmp
    # 2. every photo gets its content
    for i, rel in place.items():
        c = contents[rel]; d = [x for x in photo if x["idx"] == i][0]; e = ents[(g, i)]
        rename(where.get(rel, rel), os.path.join("restored", d["path"]), c["bytes"], c["sha"],
               "camera counter", times=(e["mtime"], e["ctime"]))
        where[rel] = None
        if c["src"] == "piece":
            claimed.add(rel)
    # 3. contents nobody in the folder wants
    for rel, tmp in where.items():
        if tmp:
            c = contents[rel]
            rename(tmp, os.path.join("unassigned_by_counter", folder, "%s__counter%s" % (os.path.basename(rel),
                   c["counter"])), c["bytes"], c["sha"], "counter fix: not this folder's shot")
log("TOTAL " + json.dumps(dict(TOT)))
