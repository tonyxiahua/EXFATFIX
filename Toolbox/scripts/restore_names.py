#!/usr/bin/python3
"""
restore_names.py - phase 2 of the free-space recovery: give the files that carve_free.py cut out of the free
space their ORIGINAL NAMES back, and complete files whose end had been cut off.

  restore_names.py MANIFEST.tsv ZERO_GROUPS.tsv ZERO_FILES.tsv RECOVERED_ROOT OUT_DIR
        [--mirror DIR]     where the normal copy of the volume lives (source of the "live" part of cut files)
        [--source DIR]     the mounted source volume (fallback for the live part; opened read-only)
        [--run N]          only groups whose data lies in the free run that starts at cluster N (repeatable)
        [--apply]          move matched files to RECOVERED_ROOT/restored/<original path>  (default: plan only)
        [--cluster-size N] default 262144

How names are found (works only on what is already on the destination disk, the source is not needed):
  * A group = consecutive zero-length entries of one directory.  zero_groups.tsv says where on disk the data of
    the group had to start (right after the previous file of that directory).
  * The carved pieces that follow that point are aligned IN ORDER with the entries of the group.  A pair counts
    as proven when the type fits and the capture time stored inside the file (EXIF / QuickTime) equals the
    creation time of the directory entry (one constant offset per group is allowed: time zone, DST), or when a
    RED clip carries the entry's own name.  Pieces between two proven neighbours are accepted "by position".
  * A file that was cut off (size = whole clusters) is completed with the piece that follows it on disk
    ("_TAIL.bin"); the file's own structure must then end exactly inside that piece, otherwise nothing is done.

Outputs in OUT_DIR:  restore_plan.tsv (one line per entry), restore_groups.tsv (one line per group),
                     restore_moves.tsv (what --apply moved, appended), exif_cache.json
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, re, json, time, argparse, subprocess, collections, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import carvelib as cl

ap = argparse.ArgumentParser()
for x in ("manifest", "groups", "files", "root", "outdir"):
    ap.add_argument(x)
ap.add_argument("--mirror", default="")
ap.add_argument("--source", default="")
ap.add_argument("--run", type=int, action="append", default=[])
ap.add_argument("--apply", action="store_true")
ap.add_argument("--cluster-size", type=int, default=262144)
ap.add_argument("--exiftool", default=RP.tool("exiftool"))
A = ap.parse_args()
CS = A.cluster_size
ROOT = os.path.realpath(A.root)
os.makedirs(A.outdir, exist_ok=True)
t0 = time.time()


def log(m):
    print(f"[{time.time() - t0:6.1f}s] {m}", flush=True)


def unesc(s):
    if "\\" not in s:
        return s
    out = []; i = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            out.append({"t": "\t", "n": "\n", "r": "\r", "\\": "\\"}.get(s[i + 1], "\\" + s[i + 1])); i += 2
        else:
            out.append(ch); i += 1
    return "".join(out)


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


_SFM = {0xF000 + i: i for i in range(1, 0x20)}
_SFM.update({0xF020: ord('"'), 0xF021: ord('*'), 0xF022: ord(':'), 0xF023: ord('<'), 0xF024: ord('>'),
             0xF025: ord('?'), 0xF026: ord('\\'), 0xF027: ord('|'), 0xF028: ord(' '), 0xF029: ord('.')})


def rel_parts(path):
    return [q.translate(_SFM) for q in path.split("/") if q not in ("", ".", "..")]


# ------------------------------------------------------------------------------------------- what an entry should hold
VIDEO = {"mp4", "mov", "m4v", "cr3", "heic", "hif", "lrf", "lrv", "insv", "nev", "3gp", "m4a", "crm"}
EXPECT = {}
for e in VIDEO: EXPECT[e] = {"isobmff", "qt"}
EXPECT["r3d"] = {"r3d", "isobmff"}
for e in ("jpg", "jpeg", "thm", "insp"): EXPECT[e] = {"jpeg"}
for e in ("wav", "avi", "webp"): EXPECT[e] = {"riff"}
for e in ("arw", "nef", "dng", "cr2", "tif", "tiff", "pef", "gpr", "srw", "3fr"): EXPECT[e] = {"tiff"}
EXPECT["raf"] = {"raf"}; EXPECT["png"] = {"png"}; EXPECT["pdf"] = {"pdf"}
for e in ("psd", "psb"): EXPECT[e] = {"psd"}
for e in ("zip", "drp", "epub", "docx", "xlsx", "pptx", "jar", "apk"): EXPECT[e] = {"zip"}
for e in ("xml", "rmd", "xmp"): EXPECT[e] = {"xml", "text"}
TIMED = {"isobmff", "qt", "jpeg", "tiff", "raf", "riff", "r3d"}


def expected_types(path):
    base = path.rsplit("/", 1)[-1]
    if base.startswith("._"):
        return {"appledouble"}
    if base == ".DS_Store":
        return {"dsstore"}
    if "." not in base:
        return None
    return EXPECT.get(base.rsplit(".", 1)[-1].lower())


# ------------------------------------------------------------------------------------------- carve manifest
Piece = collections.namedtuple("Piece", "status kind run first clusters bytes sha typ exact complete hint dst notes")
by_run = collections.defaultdict(dict)
with open(A.manifest, encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if len(p) < 16 or p[1] not in ("carved", "tail", "unk"):
            continue
        pc = Piece(p[0], p[1], int(p[2]), int(p[3]), int(p[4]), int(p[5]), p[6], p[7], p[8] == "1", p[9] == "1",
                   unesc(p[12]), unesc(p[13]), unesc(p[15]))
        by_run[pc.run][pc.first] = pc                      # a later line for the same cluster replaces an earlier one
runs = {r: sorted(d.values(), key=lambda q: q.first) for r, d in by_run.items()}
log(f"manifest: {sum(len(v) for v in runs.values())} pieces in {len(runs)} free runs")

moves_path = os.path.join(A.outdir, "restore_moves.tsv")
moved = {}                                                  # carved rel path -> restored rel path
if os.path.exists(moves_path):
    with open(moves_path, encoding="utf-8", errors="surrogateescape") as f:
        f.readline()
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 3:
                moved[unesc(p[1])] = unesc(p[2])


def piece_path(pc):
    if not pc.dst:
        return None
    rel = moved.get(pc.dst, pc.dst)
    p = os.path.join(ROOT, rel)
    return p if os.path.exists(p) else None


# ------------------------------------------------------------------------------------------- zero-length groups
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
        fl = sorted(gfiles.get(gi, []), key=lambda q: q["idx"])
        if not fl or os.path.dirname(fl[0]["path"]) != unesc(d["dir"]) or os.path.basename(fl[0]["path"]) != unesc(d["first_name"]):
            sys.exit(f"zero_groups / zero_files do not line up at group {gi}")
        d["gid"] = gi; d["entries"] = fl
        groups.append(d)
log(f"groups: {len(groups)}  ({sum(1 for g in groups if g['cursor_state'] == 'FREE')} with their data position in free space)")

# ------------------------------------------------------------------------------------------- capture times
cache_path = os.path.join(A.outdir, "exif_cache.json")
try:
    EX = json.load(open(cache_path))
except (OSError, ValueError):
    EX = {}
_DT = re.compile(r"(\d{4}):(\d\d):(\d\d) (\d\d):(\d\d):(\d\d)")


def _epoch(s):
    m = _DT.match(str(s))
    if not m:
        return None
    y, mo, d, hh, mi, ss = map(int, m.groups())
    if y < 1990 or not (1 <= mo <= 12 and 1 <= d <= 31):
        return None
    try:
        return int(time.mktime((y, mo, d, hh, mi, ss, 0, 0, -1)))       # wall clock -> epoch, like the directory entry
    except (OverflowError, ValueError):
        return None


def load_times(paths):
    need = [p for p in paths if p and p not in EX]
    for k in range(0, len(need), 400):
        part = need[k: k + 400]
        argf = os.path.join(A.outdir, "exif_args.txt")
        with open(argf, "w", encoding="utf-8", errors="surrogateescape") as o:
            o.write("\n".join(part) + "\n")
        r = subprocess.run([A.exiftool, "-j", "-q", "-q", "-fast", "-api", "LargeFileSupport=1", "-charset", "filename=utf8",
                            "-DateTimeOriginal", "-CreateDate", "-MediaCreateDate", "-CreationDate", "-Model", "-SerialNumber",
                            "-FileType", "-ImageWidth", "-ImageHeight", "-Duration", "-Warning", "-Error", "-@", argf],
                           capture_output=True)
        try:
            out = json.loads(r.stdout.decode("utf-8", "replace") or "[]")
        except ValueError:
            out = []
        got = {d.get("SourceFile"): d for d in out}
        for p in part:
            d = got.get(p, {})
            EX[p] = {k2: d[k2] for k2 in d if k2 != "SourceFile"}
        json.dump(EX, open(cache_path + ".tmp", "w")); os.replace(cache_path + ".tmp", cache_path)
        log(f"exiftool: {min(k + 400, len(need))}/{len(need)}")


def piece_time(pc):
    p = piece_path(pc)
    d = EX.get(p) if p else None
    if not d:
        return None
    for k in ("DateTimeOriginal", "CreationDate", "CreateDate", "MediaCreateDate"):
        t = _epoch(d.get(k, ""))
        if t:
            return t
    return None


# ------------------------------------------------------------------------------------------- alignment
def best_offset(E, P, tol):
    """E: [(index, time)] entries, P: [(index, time)] pieces  -> (offset, support) with entry_time = piece_time + offset"""
    if not E or not P:
        return 0, 0
    cnt = collections.Counter()
    pt = sorted(P, key=lambda q: q[1])
    for i, te in E:
        seen = set()
        for j, tp in pt:
            d = te - tp
            if abs(d) <= 2 * 86400 and d not in seen:
                seen.add(d); cnt[d] += 1
    if not cnt:
        return 0, 0
    best = None
    for d, _ in cnt.most_common(40):
        s = sum(cnt.get(d + k, 0) for k in range(-tol, tol + 1))
        if best is None or s > best[1] or (s == best[1] and abs(d) < abs(best[0])):
            best = (d, s)
    return best


def align(n, m, ok):
    """longest order-preserving matching between entries 0..n-1 and pieces 0..m-1 with ok(i, j)"""
    prev = [0] * (m + 1); back = []
    for i in range(1, n + 1):
        cur = [0] * (m + 1); bk = bytearray(m + 1)
        for j in range(1, m + 1):
            if ok(i - 1, j - 1) and prev[j - 1] + 1 > max(prev[j], cur[j - 1]):
                cur[j] = prev[j - 1] + 1; bk[j] = 1
            elif prev[j] >= cur[j - 1]:
                cur[j] = prev[j]; bk[j] = 2
            else:
                cur[j] = cur[j - 1]; bk[j] = 3
        back.append(bk); prev = cur
    pairs = []; i = n; j = m
    while i > 0 and j > 0:
        b = back[i - 1][j]
        if b == 1:
            pairs.append((i - 1, j - 1)); i -= 1; j -= 1
        elif b == 2:
            i -= 1
        else:
            j -= 1
    return pairs[::-1]


def walker_for(head):
    sg = cl.signature(head)
    if not sg or sg[0] not in cl.WALKERS:
        return None, (sg[0] if sg else "data")
    return cl.WALKERS[sg[0]](CS), sg[0]


def complete_cut(g, tail):
    """-> dict(result=..., size=..., src=..., parts=[(path, nbytes)], pad=...)"""
    rel = unesc(g["prev_path"]); live_size = int(g["prev_size"])
    cands = [os.path.join(b, *rel_parts(rel)) for b in (A.mirror, A.source) if b]
    live = next((p for p in cands if os.path.isfile(p) and os.path.getsize(p) == live_size), None)
    tp = piece_path(tail)
    if live is None:
        return dict(result="live part not available yet", rel=rel)
    if tp is None:
        return dict(result="tail file missing", rel=rel)
    with open(live, "rb") as f:
        w, typ = walker_for(f.read(4096))
    if w is None:
        return dict(result=f"no structure rule for type {typ}", rel=rel)
    off = 0; step = CS if w.limit else 32 * CS
    for path, limit in ((live, live_size), (tp, os.path.getsize(tp))):
        with open(path, "rb") as f:
            left = limit
            while left > 0 and w.active() and w.soft_end is None:
                b = f.read(min(step, left))
                if not b:
                    break
                w.feed(off, b); off += len(b); left -= len(b)
    extent = live_size + tail.clusters * CS
    while off < extent and w.active() and w.soft_end is None:   # the saved tail had its trailing zeros trimmed
        k = min(CS, extent - off)
        w.feed(off, bytes(k)); off += k
    end = w.end
    if end is None and isinstance(w, cl.BoxWalker) and w.active() and live_size < w.next <= extent:
        end = w.next                                           # last box ends inside the zero-trimmed part of the tail
    if end is None and w.soft_end is not None:
        end = w.soft_end
    if end is None:
        why = f"structure lost at {w.broken}" if w.broken is not None else "structure has no end inside the tail"
        return dict(result=why, rel=rel, typ=typ)
    if end <= live_size:
        return dict(result=f"file already complete at {end} bytes (not cut)", rel=rel, typ=typ)
    if end > extent:
        return dict(result=f"structure needs {end} bytes, live+tail hold only {extent}", rel=rel, typ=typ)
    tsz = os.path.getsize(tp)
    take = min(end - live_size, tsz)
    return dict(result="OK", rel=rel, typ=typ, size=end, live=live, tail=tp, take=take, pad=end - live_size - take,
                hint=getattr(w, "hint", ""))


def set_times(dst, mtime, ctime):
    try:
        if ctime and 0 < ctime < time.time():
            os.utime(dst, (ctime, ctime))
        if mtime and mtime > 0:
            os.utime(dst, (mtime, mtime))
    except OSError:
        pass


def restored_path(rel):
    return os.path.join(ROOT, "restored", *rel_parts(rel))


# ------------------------------------------------------------------------------------------- main
plan = open(os.path.join(A.outdir, "restore_plan.tsv"), "w", encoding="utf-8", errors="surrogateescape")
plan.write("group\tidx\tmethod\tstatus\tentry_ctime\tpiece_time\tdelta_s\tpiece_cluster\tpiece_type\tbytes\tsha256\tcarved\trestored\tpath\tnotes\n")
gsum = open(os.path.join(A.outdir, "restore_groups.tsv"), "w", encoding="utf-8", errors="surrogateescape")
gsum.write("group\tdir\tentries\tmedia\tproven\tby_position\tunmatched_media\ttime_field\toffset_s\tcut_file\tcut_result\tnote\n")
mv = open(moves_path, "a", encoding="utf-8", errors="surrogateescape")
if mv.tell() == 0:
    mv.write("time\tfrom\tto\tbytes\tsha256\n")
used = set()
TOT = collections.Counter()


def do_move(src_abs, rel, mtime, ctime, sha):
    dst = restored_path(rel)
    if os.path.commonpath([ROOT, os.path.abspath(dst)]) != ROOT:
        return None, "path escapes destination"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.lexists(dst):
        return None, "a restored file with this name already exists"
    os.rename(src_abs, dst)
    set_times(dst, mtime, ctime)
    mv.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{esc(os.path.relpath(src_abs, ROOT))}\t{esc(os.path.relpath(dst, ROOT))}\t{os.path.getsize(dst)}\t{sha}\n"); mv.flush()
    moved[os.path.relpath(src_abs, ROOT)] = os.path.relpath(dst, ROOT)
    return dst, ""


for g in groups:
    if g["cursor_state"] != "FREE":
        continue
    run = int(g["free_run_start"]); cursor = int(g["prev_end"])
    if A.run and run not in A.run:
        continue
    if run not in runs:
        continue
    ents = g["entries"]; n = len(ents)
    seq = [pc for pc in runs[run] if pc.first >= cursor]
    tail = None
    if seq and seq[0].first == cursor and seq[0].kind == "tail":
        tail = seq[0]; seq = seq[1:]
    seq = seq[: 3 * n + 200]
    m = len(seq)
    exp = [expected_types(e["path"]) for e in ents]
    load_times([piece_path(pc) for pc in seq if pc.typ in TIMED])
    ptime = [piece_time(pc) if pc.typ in TIMED else None for pc in seq]

    def type_ok(i, j):
        return exp[i] is not None and seq[j].typ in exp[i] and seq[j].first not in used

    names = [os.path.basename(e["path"]) for e in ents]
    best = None
    for field in ("ctime", "mtime"):
        E = [(i, ents[i][field]) for i in range(n) if exp[i] and (exp[i] & TIMED)]
        P = [(j, ptime[j]) for j in range(m) if ptime[j]]
        tol = 2
        off, sup = best_offset(E, P, tol)
        if best is None or sup > best[2]:
            best = (field, off, sup)
    field, off, sup = best

    def proven(i, j):
        if not type_ok(i, j):
            return False
        if seq[j].typ == "r3d" and seq[j].hint:
            return seq[j].hint.upper() == names[i].upper()
        return ptime[j] is not None and abs(ents[i][field] - ptime[j] - off) <= 3

    pairs = align(n, m, proven)
    match = {i: (j, "time+order" if not (seq[j].typ == "r3d" and seq[j].hint) else "embedded name") for i, j in pairs}
    # entries between two proven neighbours, same count of free pieces between them, types fit -> by position
    anchors = [(-1, -1)] + pairs + [(n, m)]
    for (i0, j0), (i1, j1) in zip(anchors, anchors[1:]):
        gi = list(range(i0 + 1, i1))
        if not gi:
            continue
        if i0 >= 0 and i1 < n:
            gj = list(range(j0 + 1, j1))                      # between two proven neighbours
        elif i0 < 0 and i1 < n:
            gj = list(range(j1 - len(gi), j1))                # directly in front of the first proven one
        elif i0 >= 0 and i1 >= n:
            gj = list(range(j0 + 1, j0 + 1 + len(gi)))        # directly behind the last proven one
        else:
            continue                                          # nothing proven in this group: no guessing
        if len(gj) != len(gi) or not gj or gj[0] < 0 or gj[-1] >= m:
            continue
        chain = ([j0] if i0 >= 0 else []) + gj + ([j1] if i1 < n else [])
        if all(type_ok(i, j) for i, j in zip(gi, gj)) and \
                all(seq[a].first + seq[a].clusters == seq[b].first for a, b in zip(chain, chain[1:])):
            for i, j in zip(gi, gj):
                match[i] = (j, "position")
    n_media = sum(1 for i in range(n) if exp[i] and "appledouble" not in exp[i] and "dsstore" not in exp[i])
    n_prov = sum(1 for i in match if match[i][1] != "position")
    n_pos = sum(1 for i in match if match[i][1] == "position" and seq[match[i][0]].typ not in ("appledouble", "dsstore"))
    for i, e in enumerate(ents):
        ct = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e["ctime"]))
        if i not in match:
            st = "NO_MATCH" if (exp[i] and "appledouble" not in exp[i] and "dsstore" not in exp[i]) else "IGNORED"
            plan.write(f"{g['gid']}\t{i}\t-\t{st}\t{ct}\t\t\t\t\t\t\t\t\t{esc(e['path'])}\t\n")
            TOT[st] += 1
            continue
        j, how = match[i]; pc = seq[j]; used.add(pc.first)
        pt = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ptime[j])) if ptime[j] else ""
        dl = (e[field] - ptime[j]) if ptime[j] else ""
        src_abs = piece_path(pc); status = "PLANNED"; rest = ""; note = ""
        if pc.typ in ("appledouble", "dsstore"):
            status = "IGNORED"
        elif not pc.complete or pc.status != "OK":
            status = "INCOMPLETE_PIECE"; note = pc.notes[:120]
        elif src_abs is None:
            status = "PIECE_NOT_ON_DISK"
        elif A.apply:
            if os.path.relpath(src_abs, ROOT).startswith("restored" + os.sep):
                status = "APPLIED"; rest = os.path.relpath(src_abs, ROOT)
            else:
                dst, err = do_move(src_abs, e["path"], e["mtime"], e["ctime"], pc.sha)
                status = "APPLIED" if dst else "NOT_MOVED"; rest = os.path.relpath(dst, ROOT) if dst else ""; note = err
        TOT[status] += 1; TOT[status + "_bytes"] += pc.bytes
        plan.write(f"{g['gid']}\t{i}\t{how}\t{status}\t{ct}\t{pt}\t{dl}\t{pc.first}\t{pc.typ}\t{pc.bytes}\t{pc.sha}\t{esc(pc.dst)}\t{esc(rest)}\t{esc(e['path'])}\t{esc(note)}\n")
    cut_res = ""; cut_rel = ""
    if tail is not None and g["prev_kind"] == "file":
        r = complete_cut(g, tail); cut_rel = r["rel"]; cut_res = r["result"]
        if r["result"] == "OK":
            cut_res = f"OK {r['size']} bytes ({r['typ']})"
            dst = restored_path(r["rel"])
            if A.apply and not os.path.lexists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                hh = hashlib.sha256()
                with open(dst + ".partial", "wb") as o:
                    for path, limit in ((r["live"], int(g["prev_size"])), (r["tail"], r["take"])):
                        with open(path, "rb") as f:
                            left = limit
                            while left > 0:
                                b = f.read(min(8 << 20, left))
                                if not b:
                                    break
                                o.write(b); hh.update(b); left -= len(b)
                    if r["pad"]:
                        o.write(bytes(r["pad"])); hh.update(bytes(r["pad"]))
                os.replace(dst + ".partial", dst)
                st = os.stat(r["live"])
                set_times(dst, int(st.st_mtime), int(getattr(st, "st_birthtime", 0)))
                mv.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\tCOMPLETED:{esc(os.path.relpath(r['tail'], ROOT))}\t{esc(os.path.relpath(dst, ROOT))}\t{r['size']}\t{hh.hexdigest()}\n"); mv.flush()
                cut_res += " written"
            elif os.path.lexists(dst):
                cut_res += " (already written)"
            TOT["cut_completed"] += 1
        else:
            TOT["cut_not_completed"] += 1
    gsum.write(f"{g['gid']}\t{esc(unesc(g['dir']))}\t{n}\t{n_media}\t{n_prov}\t{n_pos}\t{n_media - n_prov - n_pos}\t{field}\t{off}\t{esc(cut_rel)}\t{esc(cut_res)}\t\n")
    gsum.flush(); plan.flush()
    log(f"group {g['gid']} {unesc(g['dir'])}: entries {n}, media {n_media}, proven {n_prov}, by position {n_pos}, offset {off}s ({field}); cut file: {cut_res or '-'}")

log("TOTAL " + json.dumps(dict(TOT)))
