#!/usr/bin/python3
"""
complete_cut.py - phase 2: write the complete version of every cut-off file that cut_check.py PROVED completable.

  complete_cut.py DEVICE DUALWALK_DIR CUT_CANDIDATES.tsv CUT_CHECK.tsv COPY_MANIFEST OUT_ROOT LOG.jsonl
                  [--only RELPATH] [--apply]

The data is read from the raw source device, READ-ONLY, exactly as cut_check.py tested it:
    the file's own clusters (FAT snapshot)  +  the empty-FAT stretch behind the cut  +  the FAT chain that follows,
cut to the length the file structure gives (file_bytes).  Nothing is written to the source.
Checks for every file (all must pass, otherwise nothing is kept):
    * the first live_bytes of the result have the SHA-256 the main copy recorded for the cut file
      (the part that survived is byte for byte the file in the mirror)
    * ISO/QuickTime: the top-level boxes run exactly to the end and contain the index (moov) and the media (mdat)
      RIFF: the length in the header is the file length
The result goes to OUT_ROOT/<original path> (written as .partial, renamed when complete), with the cut file's dates.
Without --apply only the plan is printed.  Files already written (dest exists) are skipped, so it can be run again.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, mmap, pickle, json, time, hashlib, argparse, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import carvelib as cl

ap = argparse.ArgumentParser()
for x in ("device", "dualwalk", "cands", "check", "manifest", "out", "log"):
    ap.add_argument(x)
ap.add_argument("--only", action="append", default=[])
ap.add_argument("--apply", action="store_true")
A = ap.parse_args()
OUT = os.path.realpath(A.out)
if RP.on_source(OUT):
    sys.exit("refusing: OUT_ROOT is on the source volume")
csv.field_size_limit(1 << 30)

fd = os.open(A.device, os.O_RDONLY)
boot = os.pread(fd, 4096, 0)
bps = 1 << boot[108]; CS = bps << boot[109]
heap = struct.unpack_from("<I", boot, 88)[0] * bps
ff = open(os.path.join(A.dualwalk, "fat.bin"), "rb")
FAT = memoryview(mmap.mmap(ff.fileno(), 0, access=mmap.ACCESS_READ)).cast("I")
NF = len(FAT)
chains = pickle.load(open(os.path.join(A.dualwalk, "chains_cache.pkl"), "rb"))
bych = {ch[0]: ch for ch in chains}


def load(path):
    with open(path, newline="", encoding="utf-8", errors="surrogateescape") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def norm(path):
    """one spelling for a path: the raw exFAT name stores a trailing space/period of a name as U+F028/U+F029,
    the mounted volume shows the space/period, the cut lists drop it"""
    return "/".join(c.replace("", " ").replace("", ".").rstrip(" .") for c in path.split("/"))


cands = {d["path"]: d for d in load(A.cands)}
checks = [d for d in load(A.check) if d["verdict"] in ("PROVEN_EXACT", "PROVEN_LONGER") and d["type"] in ("isobmff", "qt", "riff")]
if A.only:
    only = {norm(x) for x in A.only}
    checks = [d for d in checks if norm(d["path"]) in only]
want = {norm(d["path"]): d["path"] for d in checks}
first_of = {}
with open(os.path.join(A.dualwalk, "dualwalk.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    f.readline()
    for line in f:
        p = line.rstrip("\n").split("\t")
        if p[1] == "f" and p[0] in ("T", "B") and norm(p[11]) in want:
            first_of.setdefault(want[norm(p[11])], (int(p[2]), int(p[3]), p[7] == "C"))
man = {}
with open(A.manifest, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    iP, iS, iH, iM, iD = h.index("relpath"), h.index("size"), h.index("sha256"), h.index("mtime"), h.index("dst_relpath")
    iC = h.index("birthtime") if "birthtime" in h else (h.index("ctime") if "ctime" in h else None)
    for line in f:
        p = line.rstrip("\n").split("\t")
        if norm(p[iP]) in want:
            man[want[norm(p[iP])]] = dict(size=int(p[iS]), sha=p[iH], mtime=int(p[iM]),
                                          ctime=int(p[iC]) if iC is not None else 0, dst=p[iD] or p[iP])


def live_runs(first, size, nofat):
    need = -(-size // CS)
    if nofat:
        return [(first, need)]
    runs = [[first, 1]]; c = first; seen = 1
    while seen < need:
        nx = FAT[c]
        if nx >= 0xFFFFFFF8 or nx < 2 or nx >= NF:
            break
        if nx == runs[-1][0] + runs[-1][1]:
            runs[-1][1] += 1
        else:
            runs.append([nx, 1])
        c = nx; seen += 1
    return [tuple(r) for r in runs]


def stream_runs(d):
    path = d["path"]; size = int(d["live_bytes"]); c = cands[path]
    runs = live_runs(*first_of[path])
    if sum(n for _, n in runs) * CS != size:
        raise ValueError("own chain does not cover the live size")
    P = int(c["cut_point"]); z = int(c["zero_stretch"])
    ch = bych.get(int(c["chain_head"])) if c["chain_head"] else None
    return runs + ([(P, z)] if z else []) + ([tuple(r) for r in ch[1]] if ch else [])


def read_stream(runs, total, sink):
    """feed the first `total` bytes of the stream to sink(bytes), in large reads"""
    left = total
    for s, n in runs:
        off = heap + (s - 2) * CS; nb = n * CS
        while nb > 0 and left > 0:
            k = min(nb, 32 << 20)
            b = os.pread(fd, k, off)
            if len(b) != k:
                raise IOError("short raw read at cluster %d" % s)
            use = b[:left] if left < k else b
            sink(use); left -= len(use); off += k; nb -= k
        if left <= 0:
            break
    if left > 0:
        raise IOError("stream shorter than the file")


def check_structure(path, typ, size):
    if typ == "riff":
        with open(path, "rb") as f:
            h = f.read(12)
        n = int.from_bytes(h[4:8], "little") + 8
        return (h[:4] == b"RIFF" and n == size), "RIFF length %d" % n
    pos = 0; names = []
    with open(path, "rb") as f:
        while pos + 8 <= size:
            f.seek(pos); h = f.read(16)
            n = int.from_bytes(h[:4], "big"); t = h[4:8]
            if n == 1:
                n = int.from_bytes(h[8:16], "big")
            elif n == 0:
                n = size - pos
            if n < 8 or not cl._boxtype_ok(t, n):
                return False, "bad box at %d" % pos
            names.append(t.decode("latin-1")); pos += n
    ok = pos == size and "moov" in names and ("mdat" in names or "moof" in names)
    return ok, ",".join(names[:10]) + (" end %d" % pos)


done = set()
if os.path.exists(A.log):
    for line in open(A.log, encoding="utf-8"):
        try:
            r = json.loads(line)
            if r.get("ok"):
                done.add(r["path"])
        except ValueError:
            pass
log = open(A.log, "a", encoding="utf-8") if A.apply else None
tot = 0
for d in sorted(checks, key=lambda d: int(d["file_bytes"])):
    path = d["path"]; fb = int(d["file_bytes"]); live = int(d["live_bytes"])
    m = man.get(path)
    dest = os.path.join(OUT, m["dst"] if m else path)        # the file's path in the mirror
    if path in done or os.path.lexists(dest):
        print("SKIP (already written)", path); continue
    if path not in first_of or m is None or m["size"] != live:
        print("SKIP (no snapshot entry / manifest row, or size changed)", path); continue
    tot += fb
    if not A.apply:
        print("PLAN %8.2f GB  live %6.2f GB  %s" % (fb / 1e9, live / 1e9, path)); continue
    t0 = time.time(); row = {"path": path, "file_bytes": fb, "live_bytes": live}
    try:
        runs = stream_runs(d)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        hall = hashlib.sha256(); hlive = hashlib.sha256(); seen = [0]
        with open(dest + ".partial", "wb") as o:
            def sink(b):
                o.write(b); hall.update(b)
                if seen[0] < live:
                    hlive.update(b[: live - seen[0]])
                seen[0] += len(b)
            read_stream(runs, fb, sink)
            o.flush(); os.fsync(o.fileno())
        row["live_sha_ok"] = hlive.hexdigest() == m["sha"]
        sok, sdet = check_structure(dest + ".partial", d["type"], fb)
        row.update(structure_ok=sok, structure=sdet, sha256=hall.hexdigest(), took_s=round(time.time() - t0, 1))
        if row["live_sha_ok"] and sok:
            os.rename(dest + ".partial", dest)
            mt = m["mtime"]; ct = m["ctime"]
            if ct and 0 < ct < time.time():
                os.utime(dest, (ct, ct))
            os.utime(dest, (mt, mt))
            row["ok"] = True
        else:
            row["ok"] = False
            os.rename(dest + ".partial", dest + ".FAILED_CHECK")
    except Exception as e:
        row.update(ok=False, error="%s: %s" % (type(e).__name__, e))
    log.write(json.dumps(row, ensure_ascii=False) + "\n"); log.flush()
    print(json.dumps(row, ensure_ascii=False), flush=True)
print("total %.1f GB%s" % (tot / 1e9, "" if A.apply else " (plan only)"))
