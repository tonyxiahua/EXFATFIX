#!/usr/bin/python3
"""
counter_check.py - check every photo that restore2.py (and the earlier restore steps) put back under an original name,
with the camera's own shot counter.  Reads only.

  counter_check.py RESTORE2_DIR RECOVERED_ROOT OUT.tsv

For each restored photo (cr3 / jpeg / raw) the camera counter (Nikon FileNumber, Canon ShutterCount, Fujifilm
ImageCount, others ShutterCount) is read with exiftool, and k = counter - file number in the name.
Within one folder and one camera, k only changes where the camera numbered something that is not a photo (a video
clip) or where the numbering was reset; a photo whose k differs from BOTH neighbours (by file number) that agree
with each other got the content of another shot.  Nikon's FileNumber is the file number itself (k must be 0).
OUT.tsv: one row per restored photo, with k, the neighbours' k and the verdict (OK / SUSPECT / NO_COUNTER).
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, re, json, subprocess, tempfile, collections

R2, ROOT, OUT = sys.argv[1:4]
EXIFTOOL = RP.tool("exiftool")
PHOTO = {"cr3", "jpg", "jpeg", "raf", "arw", "nef", "dng", "cr2", "tif", "tiff", "rw2", "orf", "pef", "hif", "heic"}
NUM = re.compile(r"(\d+)$")


def unesc(s):
    return s.replace("\\t", "\t").replace("\\n", "\n").replace("\\\\", "\\")


rows = []
with open(os.path.join(R2, "restore2_plan.tsv"), encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    for line in f:
        d = dict(zip(h, line.rstrip("\n").split("\t")))
        p = unesc(d["path"]); b = p.rsplit("/", 1)[-1]
        ext = b.rsplit(".", 1)[-1].lower() if "." in b else ""
        if d["status"] in ("APPLIED", "ALREADY_RESTORED") and ext in PHOTO:
            fp = os.path.join(ROOT, "restored", p)
            m = NUM.search(b.rsplit(".", 1)[0])
            if os.path.isfile(fp) and m:
                rows.append(dict(group=int(d["group"]), path=p, file=fp, n=int(m.group(1)), method=d["method"],
                                 note=d["notes"], status=d["status"], ext=ext))
print("restored photos to check:", len(rows), flush=True)

meta = {}
paths = [r["file"] for r in rows]
for k in range(0, len(paths), 400):
    with tempfile.NamedTemporaryFile("w", suffix=".args", delete=False, encoding="utf-8", errors="surrogateescape") as af:
        af.write("\n".join(paths[k:k + 400]) + "\n")
    r = subprocess.run([EXIFTOOL, "-charset", "filename=utf8", "-json", "-n", "-Make", "-Model", "-SerialNumber",
                        "-FileNumber", "-ShutterCount", "-ImageCount", "-SubSecDateTimeOriginal", "-DateTimeOriginal",
                        "-@", af.name], capture_output=True, text=True, errors="surrogateescape")
    os.unlink(af.name)
    for d in json.loads(r.stdout or "[]"):
        meta[d["SourceFile"]] = d
    print("exif read: %d/%d" % (min(k + 400, len(paths)), len(paths)), flush=True)


def counter(m):
    make = str(m.get("Make", "")).upper()
    if "NIKON" in make and isinstance(m.get("FileNumber"), int):
        return "FileNumber", m["FileNumber"]
    if "FUJI" in make and isinstance(m.get("ImageCount"), int):
        return "ImageCount", m["ImageCount"]
    if isinstance(m.get("ShutterCount"), int):
        return "ShutterCount", m["ShutterCount"]
    if isinstance(m.get("ImageCount"), int):
        return "ImageCount", m["ImageCount"]
    return None, None


for r in rows:
    m = meta.get(r["file"], {})
    r["key"], r["counter"] = counter(m)
    r["serial"] = str(m.get("SerialNumber", "")); r["model"] = str(m.get("Model", ""))
    r["shot"] = str(m.get("SubSecDateTimeOriginal") or m.get("DateTimeOriginal") or "")
    r["k"] = (r["counter"] - r["n"]) if r["counter"] is not None else None

# verdict: compare with the neighbours by file number (same group, camera serial, counter kind)
by = collections.defaultdict(list)
for r in rows:
    if r["k"] is not None:
        by[(r["group"], r["serial"], r["key"])].append(r)
RUNS = []
for key, lst in by.items():
    # runs of equal k along the file numbers: a real change of k is a step that lasts; a wrong content is a short
    # run (1-3 file numbers) between two runs with the same k
    lst.sort(key=lambda r: (r["n"], r["path"]))
    runs = []
    for r in lst:
        if runs and runs[-1]["k"] == r["k"]:
            runs[-1]["rows"].append(r)
        else:
            runs.append(dict(k=r["k"], rows=[r]))
    for j, run in enumerate(runs):
        nn = sorted(set(x["n"] for x in run["rows"]))
        before = runs[j - 1]["k"] if j else None
        after = runs[j + 1]["k"] if j + 1 < len(runs) else None
        if key[2] == "FileNumber":
            v = "OK" if run["k"] == 0 else "SUSPECT"
        elif len(runs) == 1 or len(nn) > 3:
            v = "OK"
        elif before is not None and before == after:
            v = "SUSPECT"                      # short run between two runs that agree with each other
        else:
            v = "CHECK"                        # a short run at a step or at the end: look at it
        for r in run["rows"]:
            r["verdict"] = v; r["neighbour_k"] = "%s|%s" % (before, after)
        RUNS.append((key, nn[0], nn[-1], len(run["rows"]), run["k"], v))
for r in rows:
    if r["k"] is None:
        r["verdict"] = "NO_COUNTER"; r["neighbour_k"] = ""
with open(OUT, "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write("group\tverdict\tpath\tn\tkey\tcounter\tk\tneighbour_k\tserial\tmodel\tshot\tmethod\tnote\n")
    for r in sorted(rows, key=lambda r: (r["group"], r["path"])):
        f.write("%d\t%s\t%s\t%d\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" % (
            r["group"], r["verdict"], r["path"], r["n"], r["key"] or "", "" if r["counter"] is None else r["counter"],
            "" if r["k"] is None else r["k"], r["neighbour_k"], r["serial"], r["model"], r["shot"], r["method"], r["note"]))
with open(OUT.replace(".tsv", "") + ".runs.tsv", "w", encoding="utf-8") as f:
    f.write("group\tserial\tkey\tfirst_n\tlast_n\tfiles\tk\tverdict\n")
    for (g_, s_, k_), a, b, n, kk, v in sorted(RUNS, key=lambda x: (x[0][0], x[0][1], str(x[0][2]), x[1])):
        f.write("%d\t%s\t%s\t%d\t%d\t%d\t%d\t%s\n" % (g_, s_, k_, a, b, n, kk, v))
c = collections.Counter(r["verdict"] for r in rows)
print("verdicts:", dict(c))
g = collections.defaultdict(collections.Counter)
for r in rows:
    g[r["group"]][r["verdict"]] += 1
for gid in sorted(g):
    if any(v not in ("OK", "OK_ALONE") for v in g[gid]):
        print("group", gid, dict(g[gid]), rows[[x["group"] for x in rows].index(gid)]["path"].rsplit("/", 1)[0])
