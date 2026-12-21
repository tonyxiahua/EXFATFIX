#!/usr/bin/python3
"""
carve_free.py - recover what still lies in the FREE space of an exFAT volume. The source is opened O_RDONLY.

  carve_free.py DEVICE DUALWALK_DIR SURVEY.tsv DELETED.tsv DEST_ROOT LOGDIR --tag TAG
        [--cutpoints zero_groups.tsv]   where a live file was cut off: the data that follows is kept as its tail
        [--cut-candidates FILE.tsv]     more such places (cut_candidates.py: column cut_point)
        [--from C] [--to C]             only work that starts in clusters [C, C')
        [--limit-gb G]                  stop after reading about G GB (test runs)
        [--dry-run]                     read and analyse only; nothing is written except the catalogue
        [--no-named] [--no-chains] [--no-carve]
        [--max-unknown-clusters N]      unidentified pieces longer than this are listed, not saved (0 = save all)
        [--min-free-gb N]               stop when the destination has less free space than this (default 300)
        [--chunk-clusters K]            clusters per read (default 32 = 8 MiB with 256 KiB clusters)

Three passes, each in ascending cluster order:
  N  files that DELETED directory entries still describe (name, size, first cluster or FAT chain)
                                                                        -> DEST_ROOT/named/<original path>
  C  "chain files": the old FAT still links their clusters although no directory entry points to them.
     The chain says which clusters belong together and in which order (also when other files were squeezed
     in between); the file's own structure has to confirm it.          -> DEST_ROOT/carved/<run>/<cluster>...
  S  sweep through what is left: cut into files by signature + structure, assuming a file lies in one piece;
     clusters used by N and C are stepped over.                        -> DEST_ROOT/carved/<run>/<cluster>...
     Directory clusters met on the way                                 -> DEST_ROOT/dirs/<cluster>.bin

Resumable: finished work is recorded in LOGDIR/TAG.manifest.tsv and LOGDIR/TAG.chains.tsv.
"""
import os, sys, time, json, struct, mmap, bisect, hashlib, signal, argparse, collections, errno, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import carvelib as cl

ap = argparse.ArgumentParser()
for x in ("device", "dualwalk", "survey", "deleted", "dest", "logdir"):
    ap.add_argument(x)
ap.add_argument("--tag", required=True)
ap.add_argument("--cutpoints")
ap.add_argument("--cut-candidates")
ap.add_argument("--from", dest="c_from", type=int, default=0)
ap.add_argument("--to", dest="c_to", type=int, default=1 << 40)
ap.add_argument("--limit-gb", type=float, default=0)
ap.add_argument("--dry-run", action="store_true")
ap.add_argument("--no-named", action="store_true")
ap.add_argument("--no-chains", action="store_true")
ap.add_argument("--no-carve", action="store_true")
ap.add_argument("--max-unknown-clusters", type=int, default=0)
ap.add_argument("--min-free-gb", type=float, default=300)
ap.add_argument("--chunk-clusters", type=int, default=32)
A = ap.parse_args()

dest_root = os.path.realpath(A.dest)
if not A.dry_run and not os.path.isdir(dest_root):
    sys.exit(f"destination root {dest_root} does not exist")
os.makedirs(A.logdir, exist_ok=True)
man_path = os.path.join(A.logdir, A.tag + ".manifest.tsv")
chn_path = os.path.join(A.logdir, A.tag + ".chains.tsv")
log_path = os.path.join(A.logdir, A.tag + ".log")
prog_path = os.path.join(A.logdir, A.tag + ".progress.json")
bad_path = os.path.join(A.logdir, A.tag + ".badreads.tsv")
moov_path = os.path.join(A.logdir, A.tag + ".moov.tsv")
t0 = time.time()
logf = open(log_path, "a", encoding="utf-8", errors="surrogateescape")


def log(m):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {m}"
    print(line, flush=True); logf.write(line + "\n"); logf.flush()


STOP = {"flag": False, "why": ""}


def _sig(signum, frame):
    STOP["flag"] = True; STOP["why"] = f"signal {signum}"


signal.signal(signal.SIGTERM, _sig); signal.signal(signal.SIGINT, _sig)

# ------------------------------------------------------------------------------------------- volume
fd = os.open(A.device, os.O_RDONLY)
boot = os.pread(fd, 4096, 0)
if boot[3:11] != b"EXFAT   ":
    sys.exit("not an exFAT volume")
snap_boot = open(os.path.join(A.dualwalk, "boot.bin"), "rb").read()
if boot[:512] != snap_boot[:512]:
    sys.exit("boot sector differs from the snapshot in DUALWALK_DIR - the volume changed; make a new snapshot first")
bps = 1 << boot[108]; CS = bps << boot[109]
heap = struct.unpack_from("<I", boot, 88)[0] * bps
CC = struct.unpack_from("<I", boot, 92)[0]
ff = open(os.path.join(A.dualwalk, "fat.bin"), "rb")
FATMM = mmap.mmap(ff.fileno(), 0, access=mmap.ACCESS_READ)
FAT = memoryview(FATMM).cast("I")
NFAT = len(FAT)
bitmap = open(os.path.join(A.dualwalk, "bitmap.bin"), "rb").read()


def bm_alloc(c):
    a = c - 2
    return bool(bitmap[a >> 3] >> (a & 7) & 1)


# the allocation bitmap and the FAT on disk must still be the ones the plan was made from
def _bitmap_on_disk():
    root = os.pread(fd, CS, heap + (struct.unpack_from("<I", boot, 96)[0] - 2) * CS)
    for i in range(0, len(root), 32):
        if root[i] == 0x81 and not (root[i + 1] & 1):
            fc = struct.unpack_from("<I", root, i + 20)[0]; ln = struct.unpack_from("<Q", root, i + 24)[0]
            out = bytearray(); c = fc
            while len(out) < ln:
                out += os.pread(fd, CS, heap + (c - 2) * CS)
                nx = FAT[c]
                c = nx if 2 <= nx < CC + 2 else c + 1
            return bytes(out[:ln])
        if root[i] == 0:
            break
    return None


disk_bm = _bitmap_on_disk()
if disk_bm is None:
    sys.exit("cannot read the allocation bitmap from the device")
VOLUME_CHANGED = []          # (first cluster, clusters, "now_allocated" | "now_free") since the snapshot
if disk_bm != bitmap[:len(disk_bm)]:
    # Same volume (boot sector incl. serial number matches) but something wrote to it after the snapshot.  The snapshot
    # stays the plan - it holds the old FAT chains - and the clusters whose state changed are listed, so that pieces
    # touching them can be re-checked afterwards.  Stopping here would only waste an unattended run.
    cur = None
    for bi in range(len(disk_bm)):
        d = disk_bm[bi] ^ bitmap[bi]
        if not d:
            continue
        for bit in range(8):
            if d >> bit & 1:
                c = bi * 8 + bit + 2
                st = "now_allocated" if disk_bm[bi] >> bit & 1 else "now_free"
                if cur and cur[2] == st and cur[0] + cur[1] == c:
                    cur[1] += 1
                else:
                    cur = [c, 1, st]; VOLUME_CHANGED.append(cur)
    with open(os.path.join(A.logdir, A.tag + ".changed_clusters.tsv"), "w") as cf:
        cf.write("first_cluster\tclusters\tstate\n")
        for c, n, st in VOLUME_CHANGED:
            cf.write(f"{c}\t{n}\t{st}\n")
    log(f"WARNING: the allocation bitmap on disk differs from the snapshot in {sum(v[1] for v in VOLUME_CHANGED)} clusters "
        f"({len(VOLUME_CHANGED)} runs) - the volume was written to after the snapshot; continuing with the snapshot, "
        f"changed clusters are listed in {A.tag}.changed_clusters.tsv")
fat_off = struct.unpack_from("<I", boot, 80)[0] * bps
for probe in (0, NFAT // 3, NFAT // 2, max(0, NFAT - 16384)):
    probe -= probe % 1024
    want = FATMM[4 * probe: 4 * probe + 65536]
    if os.pread(fd, 65536, fat_off + 4 * probe)[:len(want)] != want:
        log(f"WARNING: the FAT on disk differs from the snapshot near entry {probe} - the volume was written to after "
            f"the snapshot; continuing with the snapshot (it holds the old chains)")


class DeviceGone(Exception):
    """the source stopped answering: stop at once instead of 'recovering' zeros"""


FATAL_ERRNO = {errno.ENOSPC, errno.EIO, errno.ENXIO, errno.EROFS, errno.ENODEV, errno.EDQUOT}


MOOV_KIDS = {b"mvhd", b"uuid", b"udta", b"trak", b"meta", b"iods", b"mvex", b"cmov", b"prfl", b"clip", b"free"}


class DevSource:
    def __init__(self):
        self.bad = 0; self.bytes = 0
        self.moovf = open(moov_path, "a")
        if self.moovf.tell() == 0:
            self.moovf.write("cluster\toffset\tmoov_size\n")

    def note_index_boxes(self, c, b):
        """Every video index (moov box) that passes by is written down with its place on disk: the index of a camera
        file sits at the very END of the file, so this tells later where cut-off videos end."""
        i = b.find(b"moov")
        while i >= 0:
            k = i - 4
            if k >= 0 and b[i + 8: i + 12] in MOOV_KIDS:
                size = int.from_bytes(b[k: k + 4], "big")
                if 64 <= size < (1 << 31):
                    self.moovf.write(f"{c + k // CS}\t{k % CS}\t{size}\n"); self.moovf.flush()
            i = b.find(b"moov", i + 4)

    def alive(self):
        try:
            return os.pread(fd, 4096, 0)[:512] == boot[:512]
        except OSError:
            return False

    def read(self, c, n):
        off = heap + (c - 2) * CS; want = n * CS
        self.bytes += want
        try:
            b = os.pread(fd, want, off)
            if len(b) == want:
                try:
                    self.note_index_boxes(c, b)
                except Exception:
                    pass
                return b
        except OSError:
            pass
        if not self.alive():
            raise DeviceGone(f"the source device stopped answering at cluster {c}")
        parts = []
        for k in range(n):
            o = off + k * CS
            try:
                p = os.pread(fd, CS, o)
                if len(p) != CS:
                    raise OSError(5, "short read")
            except OSError:
                q = []
                for o2 in range(o, o + CS, 4096):
                    try:
                        z = os.pread(fd, 4096, o2)
                        if len(z) != 4096:
                            raise OSError(5, "short read")
                    except OSError as e:
                        if self.bad % 64 == 0 and not self.alive():
                            raise DeviceGone(f"the source device stopped answering at cluster {c + k}")
                        z = bytes(4096); self.bad += 1
                        with open(bad_path, "a") as bf:
                            bf.write(f"{c + k}\t{o2}\t{e}\n")
                    q.append(z)
                p = b"".join(q)
            parts.append(p)
        return b"".join(parts)


src = DevSource()


def runs_of(first, size, chain):
    if size <= 0 or first < 2 or first >= CC + 2:
        return []
    need = -(-size // CS)
    if chain == "C":
        return [(first, min(need, CC + 2 - first))]
    runs = []; c = first; start = first; cnt = 1; seen = 1
    while seen < need:
        nx = FAT[c]
        if nx >= 0xFFFFFFF8 or nx < 2 or nx >= CC + 2:
            break
        if nx == c + 1: cnt += 1
        else: runs.append((start, cnt)); start = nx; cnt = 1
        c = nx; seen += 1
    runs.append((start, cnt))
    return runs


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


def dest_for(path):
    parts = [q.translate(_SFM) for q in path.split("/") if q not in ("", ".", "..")]
    return os.path.join(dest_root, "named", *parts)


# ------------------------------------------------------------------------------------------- plan
free_runs = []
with open(A.survey) as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        free_runs.append((int(p[0]), int(p[1]), p[3], int(p[5])))
free_runs.sort()
free_s = [r[0] for r in free_runs]


def run_index(c):
    j = bisect.bisect_right(free_s, c) - 1
    return j if j >= 0 and free_runs[j][0] <= c < free_runs[j][0] + free_runs[j][1] else None


def run_start(c):
    j = run_index(c)
    return free_runs[j][0] if j is not None else c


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


def expected_types(path):
    base = path.rsplit("/", 1)[-1]
    if base.startswith("._"):
        return {"appledouble"}
    if base == ".DS_Store":
        return {"dsstore"}
    if "." not in base:
        return None
    return EXPECT.get(base.rsplit(".", 1)[-1].lower())


named = {}                      # first cluster -> entry (one piece)
frag = []                       # entries stored in several pieces (FAT chain)
aliases = collections.defaultdict(list)
n_cat = collections.Counter()
with open(A.deleted, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    for line in f:
        d = dict(zip(h, line.rstrip("\n").split("\t")))
        if d["kind"] != "f" or int(d["size"]) == 0:
            continue
        need = int(d["clusters"]); fr = int(d["free_in_bitmap"]); ow = int(d["owned_by_live"])
        if not (fr == need and ow == 0):
            n_cat["not recoverable (extent reused)"] += 1
            continue
        first = int(d["first_cluster"]); size = int(d["size"])
        rs = runs_of(first, size, d["chain"])
        if sum(n for _, n in rs) < need:
            n_cat["chain incomplete"] += 1
            continue
        ent = dict(first=first, size=size, valid=int(d["valid"]), mtime=int(d["mtime"]), ctime=int(d["ctime"]),
                   chain=d["chain"], path=unesc(d["path"]), runs=rs, status=d["status"])
        if len(rs) == 1:
            ent["kind"] = "named"
            if first in named:
                o = named[first]
                if o["size"] == size:
                    aliases[first].append(ent["path"]); n_cat["alias of another entry"] += 1
                    continue
                if size < o["size"]:
                    aliases[first].append(ent["path"] + f" (size {size})"); n_cat["conflict at same cluster"] += 1
                    continue
                aliases[first].append(o["path"] + f" (size {o['size']})"); n_cat["conflict at same cluster"] += 1
            named[first] = ent
        else:
            ent["kind"] = "named_frag"
            frag.append(ent)
n_cat["named contiguous"] = len(named); n_cat["named fragmented"] = len(frag)
all_named = sorted(list(named.values()) + frag, key=lambda e: (e["first"], e["kind"]))
frag_by_first = {e["first"]: e for e in frag}

cutpoints = set()
if A.cutpoints:
    with open(A.cutpoints, encoding="utf-8", errors="surrogateescape") as f:
        h = f.readline().rstrip("\n").split("\t")
        for line in f:
            d = dict(zip(h, line.rstrip("\n").split("\t")))
            if d["cursor_state"] == "FREE" and d["prev_kind"] == "file":
                cutpoints.add(int(d["prev_end"]))

if A.cut_candidates:
    with open(A.cut_candidates, encoding="utf-8", errors="surrogateescape") as f:
        h = f.readline().rstrip("\n").split("\t")
        for line in f:
            d = dict(zip(h, line.rstrip("\n").split("\t")))
            if d.get("cut_point", "").isdigit():
                cutpoints.add(int(d["cut_point"]))

todo_runs = []
for j, (s, n, head, inz) in enumerate(free_runs):
    if not (A.c_from <= s < A.c_to):
        continue
    if head == "ZERO" and inz == 0:
        continue
    todo_runs.append(j)
total_clusters = sum(free_runs[j][1] for j in todo_runs)
log(f"START {A.tag} device={A.device} dest={dest_root} dry={A.dry_run} runs={len(todo_runs)} clusters={total_clusters} "
    f"({total_clusters * CS / 1e12:.3f} TB) plan={dict(n_cat)} cutpoints={len(cutpoints)}")

# ------------------------------------------------------------------------------------------- manifest / resume
consumed = cl.Mask(CC + 2)
glue = cl.Mask(CC + 2)           # remaining parts of single files (FAT chain without a known file start)
frag_heads = set()               # ... those that lie in several pieces and were saved on their own: their first clusters


def consume(runs):
    for s, n in runs:
        consumed.set_run(s, n)


done_named = set(); runs_done = set(); resume_at = {}
if os.path.exists(man_path):
    with open(man_path, encoding="utf-8", errors="surrogateescape") as f:
        f.readline()
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) < 16:
                continue
            status, kind, run, first, ncl = p[0], p[1], int(p[2]), int(p[3]), int(p[4])
            if kind == "RUN_DONE":
                runs_done.add(run); continue
            if kind in ("named", "named_frag"):
                if status.startswith("OK"):
                    done_named.add((kind, first))
                continue
            if kind in ("carved", "tail", "unk", "dircluster"):
                endpos = int(p[16]) if len(p) > 16 and p[16] else first + ncl
                resume_at[run] = max(resume_at.get(run, 0), endpos)
man = open(man_path, "a", encoding="utf-8", errors="surrogateescape")
if man.tell() == 0:
    man.write("status\tkind\trun\tfirst_cluster\tclusters\tbytes\tsha256\ttype\texact\tcomplete\tmtime\tctime\thint\tdst\torig_path\tnotes\tendpos\n")

chains_done = {}                 # head -> status
if os.path.exists(chn_path):
    with open(chn_path, encoding="utf-8", errors="surrogateescape") as f:
        f.readline()
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) < 4:
                continue
            if p[1] == "ERROR":
                continue
            chains_done[int(p[0])] = p[1]
            rr = [tuple(map(int, q.split("+"))) for q in p[3].split()]
            if p[1].replace("DRY_", "").startswith("OK") or p[1] == "NOT_SAVED":
                consume(rr)
                if p[2] == "data" and rr:
                    frag_heads.add(int(p[0]))
            elif p[1] == "HEADLESS":
                for s_, n_ in rr:
                    glue.set_run(s_, n_)
chn = open(chn_path, "a", encoding="utf-8", errors="surrogateescape")
if chn.tell() == 0:
    chn.write("head\tstatus\ttype\tused_runs\tchain_clusters\tchain_runs\tchain_end\tnote\n")


def mrow(status, kind, run, first, ncl, nbytes, sha, typ, exact, complete, mtime, ctime, hint, dst, orig, notes, endpos=""):
    rel = os.path.relpath(dst, dest_root) if dst else ""
    man.write(f"{status}\t{kind}\t{run}\t{first}\t{ncl}\t{nbytes}\t{sha}\t{typ}\t{int(bool(exact))}\t{int(bool(complete))}\t{mtime}\t{ctime}\t"
              f"{esc(hint)}\t{esc(rel)}\t{esc(orig)}\t{esc('; '.join(notes))}\t{endpos}\n")
    man.flush()


ST = collections.Counter()
last_prog = [0.0]; cur_run = [0]; pos_now = [0]; phase = ["start"]


def progress(force=False):
    now = time.time()
    if not force and now - last_prog[0] < 30:
        return
    last_prog[0] = now
    el = now - t0
    rate = src.bytes / el if el > 0 else 0
    left = max(0, total_clusters * CS - src.bytes)
    d = dict(tag=A.tag, updated=time.strftime("%Y-%m-%d %H:%M:%S"), elapsed_s=round(el), phase=phase[0], run=cur_run[0],
             cluster=pos_now[0], read_GB=round(src.bytes / 1e9, 2), total_GB=round(total_clusters * CS / 1e9, 2),
             MBps=round(rate / 1e6, 1), eta_h=round(left / rate / 3600, 2) if rate > 0 else None, bad_reads=src.bad,
             **{k: v for k, v in ST.items()})
    with open(prog_path + ".tmp", "w") as pf:
        json.dump(d, pf)
    os.replace(prog_path + ".tmp", prog_path)
    if force or int(el) % 300 < 31:
        log("progress " + json.dumps(d, ensure_ascii=False))


def space_ok():
    if A.dry_run:
        return True
    st = os.statvfs(dest_root)
    return st.f_bavail * st.f_frsize > A.min_free_gb * 1e9


_sp = [time.time()]


def should_stop():
    progress()
    if STOP["flag"]:
        return True
    if time.time() - _sp[0] > 60:
        _sp[0] = time.time()
        if not space_ok():
            STOP["flag"] = True; STOP["why"] = "destination nearly full"; return True
    if A.limit_gb and src.bytes > A.limit_gb * 1e9:
        STOP["flag"] = True; STOP["why"] = "limit reached"; return True
    return False


TMP = os.path.join(dest_root, f".carve_{A.tag}.partial")


class FileSink:
    """everything is first written to one temporary file and moved to its final name when it is complete"""

    def __init__(self):
        self.n = 0; self.h = hashlib.sha256(); self.overflow = False
        self.f = open(TMP, "wb")

    def write(self, b):
        self.f.write(b); self.h.update(b); self.n += len(b)

    def digest(self):
        return self.h.hexdigest()

    def commit(self, final):
        self.f.close()
        os.makedirs(os.path.dirname(final), exist_ok=True)
        os.replace(TMP, final)                # the name contains the cluster number: same name = same data
        return final

    def abort(self):
        try:
            self.f.close()
            os.truncate(TMP, 0)
        except OSError:
            pass


def file_sha(path):
    hh = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            bb = fh.read(8 << 20)
            if not bb:
                break
            hh.update(bb)
    return hh.hexdigest()


def set_times(dst, mtime, ctime):
    try:
        if ctime and 0 < ctime < time.time():
            os.utime(dst, (ctime, ctime))          # an earlier mtime also pulls the creation date back
        if mtime and mtime > 0:
            os.utime(dst, (mtime, mtime))
    except OSError:
        pass


def guarded(what, fn, *a):
    """-> (True, result) | (False, None) after an error that concerns this one item only.  Errors that would make every
    further item wrong (source gone, destination full or failing) set STOP instead and return (True, None)."""
    try:
        return True, fn(*a)
    except DeviceGone as e:
        STOP["flag"] = True; STOP["why"] = str(e)
    except OSError as e:
        if e.errno in FATAL_ERRNO or not os.path.isdir(dest_root):
            STOP["flag"] = True; STOP["why"] = f"I/O error ({e}) at {what}"
        else:
            ST["item_errors"] += 1
            log(f"ERROR at {what}: {e!r}\n" + traceback.format_exc())
            return False, None
    except Exception:
        ST["item_errors"] += 1
        log(f"ERROR at {what}:\n" + traceback.format_exc())
        return False, None
    log(f"FATAL at {what}: {STOP['why']}")
    return True, None


# ------------------------------------------------------------------------------------------- pass N: named files
def head_type(d):
    sg = cl.signature(d)
    if sg:
        return sg[0]
    if d[:64] == bytes(64) and not any(d[:4096]):
        return "zero"
    return "text" if cl.looks_like_text(d) else "data"


def struct_verdict(w, size):
    if w is None:
        return ""
    ok = "structure ok"
    if isinstance(w, cl.BoxWalker) and w.boxes and w.index_note():
        ok = "STRUCTURE " + w.index_note()
    if w.end is not None:
        return ok if w.end == size else f"STRUCTURE says {w.end} bytes"
    if isinstance(w, cl.BoxWalker) and w.active() and w.next == size:
        return ok
    if w.broken is not None:
        return f"STRUCTURE lost at {w.broken}"
    if w.soft_end is not None:
        return "structure ok" if w.soft_end == size else (f"structure needs >= {w.soft_end}" if w.soft_end > size else "")
    if w.active():
        nx = getattr(w, "next", None)
        return f"STRUCTURE incomplete (next element at {nx})" if nx is not None and nx > size else ""
    return ""


def copy_extent_file(ent, run, kind, extra_notes=()):
    """-> True if written (or already there), False if the entry is stale (content is something else), None if stopped"""
    first = ent["first"]; size = ent["size"]; path = ent["path"]
    head = src.read(first, 1)
    got = head_type(head[:4096])
    exp = expected_types(path)
    notes = list(extra_notes)
    if exp is not None and got not in exp:
        ST["named_stale"] += 1
        mrow("STALE_ENTRY", kind, run, first, 0, size, "-", got, 0, 0, ent["mtime"], ent["ctime"], "", "", path,
             [f"entry expects {'/'.join(sorted(exp))}, cluster holds {got}"])
        return False
    if got == "zero":
        notes.append("first cluster is all zeros")
    dst = dest_for(path)
    if os.path.commonpath([dest_root, os.path.abspath(dst)]) != dest_root:
        mrow("REFUSED", kind, run, first, 0, size, "-", got, 0, 0, ent["mtime"], ent["ctime"], "", "", path, ["path escapes destination"])
        return True
    W = cl.WALKERS.get(got)
    w = W(CS) if W else None
    h = hashlib.sha256(); sink = None
    if not A.dry_run:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        sink = open(dst + ".partial", "wb")
    left = size; vleft = min(ent["valid"], size) if 0 < ent["valid"] <= size else size
    fed = 0; ncl_total = 0
    for s, n in ent["runs"]:
        c = s
        while c < s + n and left > 0:
            k = min(A.chunk_clusters, s + n - c)
            b = head if (c == first and k == 1) else src.read(c, k)
            if w is not None and w.active() and w.soft_end is None:
                if w.limit:
                    for o in range(0, len(b), CS):
                        if not w.active():
                            break
                        w.feed(fed + o, b[o: o + CS])
                else:
                    w.feed(fed, b)
            fed += len(b)
            take = min(len(b), left)
            piece = b[:take] if take < len(b) else b
            if vleft < take:
                piece = piece[:max(vleft, 0)] + bytes(take - max(vleft, 0))
            h.update(piece)
            if sink:
                sink.write(piece)
            left -= take; vleft -= take; c += k; ncl_total += k
            pos_now[0] = c
            if should_stop():
                if sink:
                    sink.close()
                return None
    v = struct_verdict(w, size)
    if v:
        notes.append(v)
    if first in aliases and kind == "named":
        notes.append("also listed as: " + " | ".join(aliases[first][:4]))
    if len(ent["runs"]) > 1:
        notes.append(f"stored in {len(ent['runs'])} pieces")
    notes.append(ent["status"])
    status = "OK" if not v.startswith("STRUCTURE") else "OK_SUSPECT"
    if sink:
        sink.close()
        part = dst + ".partial"
        if os.path.lexists(dst) and not (os.path.getsize(dst) == size and file_sha(dst) == h.hexdigest()):
            base, ext = os.path.splitext(dst); k = 2
            while os.path.lexists(f"{base}.dup{k}{ext}") and not (os.path.getsize(f"{base}.dup{k}{ext}") == size and file_sha(f"{base}.dup{k}{ext}") == h.hexdigest()):
                k += 1
            dst = f"{base}.dup{k}{ext}"; notes.append("another file already has this name; saved as .dupN")
        os.replace(part, dst)
        set_times(dst, ent["mtime"], ent["ctime"])
    if A.dry_run:
        status = "DRY_" + status
    ST["named_ok" if status.endswith("OK") else "named_suspect"] += 1; ST["named_bytes"] += size
    mrow(status, kind, run, first, ncl_total, size, h.hexdigest(), got, 1, status.endswith("OK"), ent["mtime"], ent["ctime"], "",
         dst, path, notes)
    return True


if not STOP["flag"]:
    phase[0] = "N named"
    for ent in all_named:
        if not (A.c_from <= ent["first"] < A.c_to):
            continue
        key = (ent["kind"], ent["first"])
        if key in done_named:
            consume(ent["runs"]); continue
        if A.no_named:
            continue
        if should_stop():
            break
        cur_run[0] = run_start(ent["first"])
        overlap = any(consumed.next_set(s, s + n) < s + n for s, n in ent["runs"])
        ok, r = guarded(f"named file {ent['path']!r} (cluster {ent['first']})", copy_extent_file, ent, cur_run[0], ent["kind"],
                        ["overlaps another recovered file"] if overlap else [])
        if not ok:
            mrow("ERROR", ent["kind"], cur_run[0], ent["first"], 0, ent["size"], "-", "", 0, 0, ent["mtime"], ent["ctime"], "", "",
                 ent["path"], ["internal error, see the log; will be tried again by the next run"])
            continue
        if r is None:
            break
        if r:
            consume(ent["runs"])
    log(f"pass N done: {json.dumps({k: v for k, v in ST.items() if k.startswith('named')})} consumed_clusters={consumed.count}")


# ------------------------------------------------------------------------------------------- pass C: chain files
def build_chains():
    """every FAT chain that starts in free space: [(head, runs, end_kind, clusters)] in ascending head order"""
    import pickle
    cache = os.path.join(A.dualwalk, "chains_cache.pkl")
    if os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(os.path.join(A.dualwalk, "fat.bin")):
        allc = pickle.load(open(cache, "rb"))
    else:
        allc = _build_chains_all()
        with open(cache + ".tmp", "wb") as o:
            pickle.dump(allc, o)
        os.replace(cache + ".tmp", cache)
    out = [x for x in allc if A.c_from <= x[0] < A.c_to]
    log(f"FAT chains that start in free space: {len(allc)} on the volume, {len(out)} in range "
        f"({sum(x[3] for x in out) * CS / 1e12:.3f} TB, {sum(1 for x in out if len(x[1]) > 1)} in several pieces)")
    return out


def _build_chains_all():
    t1 = time.time()
    Z = bytes(4 << 20)
    target = bytearray(NFAT // 8 + 1)
    nz = []
    for s, n, _h, _i in free_runs:
        raw = FATMM[4 * s: 4 * (s + n)]
        if len(raw) <= len(Z) and raw == Z[:len(raw)]:
            continue
        nz.append((s, n))
        mv = memoryview(raw).cast("I")
        for i in range(n):
            v = mv[i]
            if v and 2 <= v < NFAT:
                target[v >> 3] |= 1 << (v & 7)
    heads = []
    for s, n in nz:
        mv = memoryview(FATMM[4 * s: 4 * (s + n)]).cast("I")
        for i in range(n):
            if mv[i]:
                c = s + i
                if not (target[c >> 3] >> (c & 7) & 1):
                    heads.append(c)
    visited = bytearray(NFAT // 8 + 1)
    out = []
    for h in heads:
        c = h; s = h; n = 1; total = 1; runs = []
        visited[c >> 3] |= 1 << (c & 7)
        while True:
            v = FAT[c]
            if v >= 0xFFFFFFF8: end = "EOC"; break
            if v == 0: end = "ZERO"; break
            if not (2 <= v < CC + 2): end = "BAD"; break
            if bm_alloc(v): end = "ALLOC"; break
            if visited[v >> 3] >> (v & 7) & 1: end = "XLINK"; break
            visited[v >> 3] |= 1 << (v & 7)
            if v == c + 1:
                n += 1
            else:
                runs.append((s, n)); s = v; n = 1
            c = v; total += 1
        runs.append((s, n))
        out.append((h, runs, end, total))
    log(f"FAT chain map built in {time.time() - t1:.0f}s")
    return out


def chain_pieces(runs, end_kind):
    """(cluster, count, part_of_chain) in file order; after a chain without end mark: the clusters that follow on disk"""
    K = A.chunk_clusters; last = None
    for s, n in runs:
        c = s
        while c < s + n:
            k = min(K, s + n - c)
            ns = consumed.next_set(c, c + k)
            if ns == c:
                return
            yield c, ns - c, True
            last = c + (ns - c)
            if ns < c + k:
                return
            c += k
    if end_kind != "EOC" and last is not None:
        c = last
        while c < CC + 2:
            j = 0
            while j < K and c + j < CC + 2 and not bm_alloc(c + j) and not consumed.get(c + j):
                j += 1
            if j == 0:
                return
            yield c, j, False
            if j < K:
                return
            c += j


STRONG = (b"ftyp", b"RED2")
SKIP_SAVE = {"appledouble", "dsstore"}


def chain_name(run, first, typ, ext, hint, kind):
    if typ == "r3d" and hint:
        name = f"{first:09d}__{hint}"
    elif kind == "tail":
        name = f"{first:09d}_TAIL.bin"
    elif kind == "fragment":
        name = f"{first:09d}_FRAGMENT.bin"
    elif typ == "data":
        name = f"{first:09d}_unknown.bin"
    else:
        name = f"{first:09d}.{ext}"
    return os.path.join(dest_root, "carved", f"{run:09d}", name)


def extract_chain(h, runs, end_kind, total):
    """-> status string, or None when stopped"""
    head = src.read(h, 1)
    sg = cl.signature(head[:4096])
    if sg is not None and sg[0] == "exfatdir":
        return "SKIP_DIR", [], "", "directory clusters are saved by the sweep"
    if sg is None:
        if cl.looks_like_text(head[:4096]):
            sg = ("text", "txt", "")
        elif len(runs) < 2:
            return "HEADLESS", list(runs), "data", "no known file start; kept together by the sweep"
    kind = "chain"
    if sg is None:
        kind = "tail" if h in cutpoints else "fragment"
        typ, ext, brand = "data", "bin", ""
    else:
        typ, ext, brand = sg
    W = cl.WALKERS.get(typ)
    w = W(CS) if W else None
    run = run_start(h)
    if A.dry_run:
        sink = cl.NullSink(False)
    elif typ in SKIP_SAVE:
        sink = cl.NullSink(True)
    else:
        sink = FileSink()
    pend = b""; fed = 0; used = []; E = None; why = ""; foreign = None; weak_at = None

    def add(c, data):
        nonlocal pend, fed
        if pend:
            sink.write(pend)
        if len(data) > CS:
            sink.write(data[:-CS])
        pend = bytes(data[-CS:])
        fed += len(data)
        if used and used[-1][0] + used[-1][1] == c:
            used[-1] = (used[-1][0], used[-1][1] + len(data) // CS)
        else:
            used.append((c, len(data) // CS))

    in_chain_clusters = 0
    for c, k, in_chain in chain_pieces(runs, end_kind):
        b = memoryview(src.read(c, k))
        cut = None
        for j in range(k):
            if fed + j * CS == 0:
                continue
            q = j * CS
            sgj = cl.signature(b[q: q + 512])
            if sgj is None:
                continue
            if bytes(b[q + 4: q + 8]) in STRONG:
                cut = j; break
            if weak_at is None and sgj[0] != "qt":
                weak_at = c + j                  # only matters for files whose structure cannot be checked
        data = b[: cut * CS] if cut is not None else b
        if len(data):
            if w is not None and w.active() and w.soft_end is None:
                if w.limit:
                    for o in range(0, len(data), CS):
                        if not w.active():
                            break
                        w.feed(fed + o, data[o: o + CS])
                else:
                    w.feed(fed, data)
            if w is not None and w.end is not None:
                E = w.end
            elif cut is not None and isinstance(w, cl.BoxWalker) and w.active() and w.next == fed + len(data):
                E = w.next                       # the next file starts exactly where this one's last box ends
            if E is not None and E <= fed + len(data):
                ncl = -(-max(0, E - fed) // CS)
                if ncl:
                    add(c, data[: ncl * CS])
                    if in_chain:
                        in_chain_clusters += ncl
                break
            add(c, data)
            if in_chain:
                in_chain_clusters += len(data) // CS
            if w is not None and w.broken is not None:
                if isinstance(w, cl.R3DWalker) and w.chunks >= 2 and w.broken == w.next and end_kind == "EOC" \
                        and in_chain_clusters == total and fed - CS < w.broken <= fed:
                    E = w.broken; w.broken = None      # every chunk fits and the chain ends here: only the end marker is missing
                    w.notes[-1:] = ["no REOF end marker (the camera did not close this file)"]
                else:
                    why = f"structure lost at {w.broken}"
                break
        if cut is not None:
            foreign = c + cut; break
        pos_now[0] = c + k
        if should_stop():
            ab = getattr(sink, "abort", None)
            if ab:
                ab()
            return None
        E = w.end if (w is not None and w.end is not None) else E
    flushed = fed - len(pend)
    exact = False; complete = True; status = None; notes = list(w.notes) if w else []
    if isinstance(w, cl.BoxWalker):
        notes.append("boxes " + w.summary())
    if E is not None and E <= fed:
        if E > flushed:
            sink.write(pend[: E - flushed]); exact = True
        else:
            sink.write(pend); notes.append(f"structure ends at {E}")
        status = "OK"
        ucl = sum(n for _, n in used)
        if len(used) > 1 and getattr(w, "mpf_bad", False):
            status = "REJECT"; notes.append("the pieces do not fit together (JPEG index)")
        elif end_kind == "EOC" and in_chain_clusters < total and len(used) > 1:
            status = "REJECT"                    # not this file's own chain: do not trust its order
            notes.append(f"FAT chain is {total - in_chain_clusters} clusters longer than the file and not in one piece")
        elif end_kind == "EOC" and in_chain_clusters < total:
            notes.append(f"FAT chain has {total - in_chain_clusters} more clusters than the file needs (left to the sweep)")
        elif end_kind != "EOC":
            notes.append(f"FAT chain ends without mark ({end_kind}) after {in_chain_clusters} clusters; the rest follows on disk")
        if isinstance(w, cl.BoxWalker) and w.boxes and w.index_note():
            complete = False; notes.append(w.index_note())
    elif why or foreign is not None or end_kind != "EOC" or (len(used) > 1 and getattr(w, "mpf_bad", False)):
        status = "REJECT"
        notes.append(why or (f"another file starts inside the chain at cluster {foreign}" if foreign is not None
                             else f"chain ends without mark ({end_kind}) and the structure does not end"))
    elif (w is None or w.open_ended or (w.soft_end is not None and w.soft_end <= fed)) and weak_at is not None:
        status = "REJECT"; notes.append(f"another file seems to start inside the chain at cluster {weak_at}")
    elif w is None or w.open_ended or (w.soft_end is not None and w.soft_end <= fed):
        q = pend.rstrip(b"\0") or pend[:1]
        sink.write(q); status = "OK"
        notes.append("extent from the FAT chain" + (f"; trailing zeros trimmed {len(pend) - len(q)}" if len(q) < len(pend) else ""))
    elif isinstance(w, cl.BoxWalker) and w.active() and w.next == fed:
        sink.write(pend); exact = True; status = "OK"
        if w.boxes and w.index_note():
            complete = False; notes.append(w.index_note())
    else:
        sink.write(pend); status = "OK"; complete = False
        notes.append("the file's structure goes on beyond the end of its FAT chain")
    if status == "REJECT":
        ab = getattr(sink, "abort", None)
        if ab:
            ab()
        ST["chain_rejected"] += 1
        return "REJECT", [], typ, "; ".join(notes)
    if w is not None and w.broken is not None:
        complete = False
    hint = w.hint if w else ""
    if typ == "tiff" and hint:
        ext = hint
    if brand:
        notes.append("brand " + str(brand))
    if len(used) > 1:
        notes.append(f"stored in {len(used)} pieces: " + " ".join(f"{s}+{n}" for s, n in used[:8]) + (" ..." if len(used) > 8 else ""))
    notes.append("FAT chain")
    dst = ""; st = "OK" if complete else "OK_INCOMPLETE"
    if isinstance(sink, FileSink):
        dst = sink.commit(chain_name(run, h, typ, ext, hint, kind))
    elif typ in SKIP_SAVE and not A.dry_run:
        st = "NOT_SAVED"
    if A.dry_run:
        st = "DRY_" + st
    ST[f"chain_{typ}"] += 1
    if dst:
        ST["chain_bytes"] += sink.n
    ucl = sum(n for _, n in used)
    mrow(st, kind, run, h, ucl, sink.n, sink.digest(), typ, exact, complete, 0, 0, hint, dst, "", notes)
    return st, used, typ, "; ".join(notes[-3:])


if not STOP["flag"] and not A.no_chains:
    phase[0] = "C chains"
    for h, runs, end_kind, total in build_chains():
        if h in chains_done:
            continue
        if consumed.get(h) or bm_alloc(h):
            continue
        if should_stop() or not space_ok():
            STOP["flag"] = True; STOP["why"] = STOP["why"] or "destination nearly full"; break
        cur_run[0] = run_start(h); pos_now[0] = h
        ok, r = guarded(f"chain {h}", extract_chain, h, runs, end_kind, total)
        if not ok:
            chn.write(f"{h}\tERROR\t\t\t{total}\t{len(runs)}\t{end_kind}\tinternal error, see the log\n"); chn.flush()
            continue
        if r is None:
            break
        st, used, typ, note = r
        if st.endswith("OK") or st.endswith("OK_INCOMPLETE") or st == "NOT_SAVED":
            consume(used)
            if typ == "data" and used:
                frag_heads.add(h)
        elif st == "HEADLESS":
            for s_, n_ in used:
                glue.set_run(s_, n_)
        chn.write(f"{h}\t{st}\t{typ}\t{' '.join(f'{s}+{n}' for s, n in used)}\t{total}\t{len(runs)}\t{end_kind}\t{esc(note)}\n"); chn.flush()
    log(f"pass C done: {json.dumps({k: v for k, v in ST.items() if k.startswith('chain')})} consumed_clusters={consumed.count}")

# ------------------------------------------------------------------------------------------- pass S: sweep
state = {"run": 0}


def make_sink(kind, first, typ):
    if A.dry_run:
        return cl.NullSink(False)
    if typ in SKIP_SAVE:
        return cl.NullSink(True)
    if kind == "unk" and A.max_unknown_clusters:
        return cl.MemSink(A.max_unknown_clusters * CS)
    return FileSink()


def carved_done(info, sink):
    run = state["run"]; first = info["first"]; typ = info["typ"]; ext = info["ext"]; hint = info["hint"]
    notes = list(info["notes"]); notes.append(info["why"])
    if info["info"]:
        notes.append("brand " + str(info["info"]))
    fnx = FAT[first] if first < NFAT else 0
    if fnx not in (0, first + 1) and 2 <= fnx < CC + 2:
        notes.append(f"old FAT link -> {fnx}")
    if typ == "tiff" and hint:
        ext = hint
    final = chain_name(run, first, typ, ext, hint, info["kind"])
    dst = ""; status = "OK" if info["complete"] else "OK_INCOMPLETE"
    if isinstance(sink, FileSink):
        dst = sink.commit(final)
    elif isinstance(sink, cl.MemSink):
        if sink.overflow:
            status = "SKIPPED_UNKNOWN"
            ST["unknown_skipped_bytes"] += sink.n
        else:
            dst = final
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst + ".partial", "wb") as o:
                o.write(sink.data())
            os.replace(dst + ".partial", dst)
    elif typ in SKIP_SAVE and not A.dry_run:
        status = "NOT_SAVED"
    elif A.dry_run:
        status = "DRY_" + status
    ST[f"carved_{typ}"] += 1
    if dst:
        ST["carved_bytes"] += sink.n
    mrow(status, info["kind"], run, first, info["clusters"], sink.n, sink.digest() if not getattr(sink, "overflow", False) else "-",
         typ, info["exact"], info["complete"], 0, 0, hint, dst, "", notes, info["endpos"])
    pos_now[0] = info["endpos"]
    progress()


def on_dir(cluster, data):
    ST["dir_clusters"] += 1
    dst = ""
    if not A.dry_run:
        dst = os.path.join(dest_root, "dirs", f"{cluster:09d}.bin")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as o:
            o.write(data)
    mrow("OK", "dircluster", state["run"], cluster, 1, len(data), hashlib.sha256(data).hexdigest(), "exfatdir", 1, 1, 0, 0, "", dst, "", [],
         cluster + 1)


carver = cl.Carver(src, CS, make_sink, carved_done, on_dir=on_dir, chunk_clusters=A.chunk_clusters, should_stop=should_stop,
                   mask=consumed, cutpoints=cutpoints, is_eoc=lambda c: FAT[c] >= 0xFFFFFFF8, glue=glue, cont_heads=frag_heads)

sweep_errors = [0]


def save_alone(run, c):
    """the first cluster of a piece whose handling failed: kept as a file of its own, the rest follows as plain data"""
    if consumed.get(c):
        return
    b = src.read(c, 1)
    if not b.strip(b"\0"):
        return
    dst = ""; status = "OK_INCOMPLETE"
    if A.dry_run:
        status = "DRY_" + status
    else:
        dst = chain_name(run, c, "data", "bin", "", "unk")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst + ".partial", "wb") as o:
            o.write(b)
        os.replace(dst + ".partial", dst)
    mrow(status, "unk", run, c, 1, len(b), hashlib.sha256(b).hexdigest(), "data", 0, 0, 0, 0, "", dst, "",
         ["saved alone after an internal error: this is the first cluster of the piece that follows"], c + 1)


if not STOP["flag"] and not A.no_carve:
    phase[0] = "S sweep"
    for j in todo_runs:
        rs, rn, head, inz = free_runs[j]
        if rs in runs_done:
            continue
        if STOP["flag"]:
            break
        if not space_ok():
            STOP["flag"] = True; STOP["why"] = "destination nearly full"; break
        state["run"] = rs; cur_run[0] = rs
        end = rs + rn
        pos = max(rs, min(end, resume_at.get(rs, rs)))
        tries = 0; failed = False
        while pos < end:
            pos_now[0] = pos
            ok, r = guarded(f"sweep of free run {rs}+{rn} from cluster {pos}", carver.span, pos, end)
            if ok:
                break
            # The piece that was open is not saved.  Its first cluster is kept as a file of its own and the sweep goes on
            # with the cluster behind it, so that all of its data is still saved (as data without a name).
            tries += 1; sweep_errors[0] += 1
            if tries > 20 or sweep_errors[0] > 400:
                failed = True; break
            fb = carver.open_first if carver.open_first is not None else carver.at
            fb = min(max(fb, pos), end - 1); carver.open_first = None
            guarded(f"saving cluster {fb} alone", save_alone, rs, fb)
            if STOP["flag"]:
                break
            pos = fb + 1
        else:
            ok, r = True, end
        if failed:
            mrow("ERROR", "RUN_ERROR", rs, rs, rn, 0, "-", "", 0, 0, 0, 0, "", "", "", ["internal errors, see the log"], pos)
            continue
        if r is None or STOP["flag"]:
            break
        pos_now[0] = r
        if r < end:
            break
        mrow("OK", "RUN_DONE", rs, rs, rn, 0, "-", "", 1, 1, 0, 0, "", "", "", [])

progress(True)
log(f"{'STOPPED (' + STOP['why'] + ')' if STOP['flag'] else 'DONE'} " + json.dumps(dict(ST), ensure_ascii=False) +
    f" carver={json.dumps(carver.stats)} read_GB={src.bytes / 1e9:.1f} elapsed_s={round(time.time() - t0)} bad_reads={src.bad}")
sys.exit(3 if STOP["flag"] else 0)
