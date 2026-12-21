#!/usr/bin/python3
"""
find_copies.py - for every damaged file (0 bytes, or cut off), look for a complete copy of the same file somewhere else
on the drive (the mirror on Rescue is read, nothing is written there).

  find_copies.py MIRROR_ROOT MANIFEST ZERO_TSV CUT_TSV CUT_CHECK_TSV REBUILD_LIST OUT_TSV

Evidence used:
  cut file    the copy is longer and has the same bytes as the surviving part (first, middle and last 64 KiB compared);
              it counts as complete when it is not itself on a damaged list and, for MP4/MOV, has its index (moov)
  0-byte file the copy has the same name and the same modification time (to the second) and is not itself damaged;
              same name only is listed with lower confidence for DJI_<date><time> names, which are unique per camera
"""
import os, sys, csv, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

MIRROR, MANIFEST, ZERO, CUT, CUTCHK, RLIST, OUT = sys.argv[1:8]
csv.field_size_limit(1 << 30)
BLK = 65536


def rows(path):
    with open(path, newline="") as f:
        r = csv.reader(f, delimiter="\t")
        head = next(r)
        for x in r:
            yield dict(zip(head, x))


man = {}; byname = {}
for r in rows(MANIFEST):
    if r["status"] != "OK":
        continue
    rel = r["relpath"]; name = os.path.basename(rel)
    if name.startswith("._"):
        continue
    e = (rel, r["dst_relpath"] or rel, int(r["size"]), int(r["mtime"]))
    man[rel] = e
    byname.setdefault(name, []).append(e)

damaged = {}
for r in rows(ZERO):
    damaged[r["path"]] = "zero"
for r in rows(CUT):
    damaged[r["path"]] = "cut"
for l in open(RLIST):
    p = l.rstrip("\n").split("\t")[0]
    if p and p in man and man[p][2] > 0:
        damaged[p] = "cut"
full_size = {r["path"]: int(r["file_bytes"]) for r in rows(CUTCHK) if r.get("file_bytes", "").isdigit()}


def block(path, off):
    with open(path, "rb") as f:
        f.seek(off); return f.read(BLK)


def has_moov(path):
    try:
        return any(t == b"moov" for t, p, hs, s in mp4lib.top_level(path))
    except Exception:
        return False


def is_iso(path):
    with open(path, "rb") as f:
        h = f.read(12)
    return h[4:8] in (b"ftyp", b"wide", b"free", b"mdat", b"moov", b"skip")


out = []
for rel, kind in sorted(damaged.items()):
    if rel not in man:
        continue
    _, dst, size, mtime = man[rel]
    name = os.path.basename(rel)
    for crel, cdst, csize, cmtime in byname.get(name, []):
        if crel == rel or csize <= size or crel in damaged:
            continue
        cpath = os.path.join(MIRROR, cdst)
        try:
            if kind == "cut":
                a = os.path.join(MIRROR, dst)
                offs = sorted({0, (size // 2) // BLK * BLK, max(0, size - BLK)})
                if not all(block(a, o)[:min(BLK, size - o)] == block(cpath, o)[:min(BLK, size - o)] for o in offs):
                    continue
                evidence = "same bytes as the surviving %.2f GB" % (size / 1e9)
                conf = "certain"
            else:
                if len(byname[name]) > 3:      # common names (__init__.py, HEAD, ...) say nothing about the content
                    continue
                # inside one project tree, equal names in different folders are different files (cuda/ vs cudnn/)
                if rel.split("/")[0] == crel.split("/")[0] and \
                        os.path.basename(os.path.dirname(rel)) != os.path.basename(os.path.dirname(crel)):
                    continue
                if cmtime == mtime:
                    evidence = "same name and same modification time"; conf = "very likely"
                elif re.match(r"DJI_\d{14}_\d{4}", name):
                    evidence = "same DJI name (recording time and number)"; conf = "likely"
                else:
                    continue
            iso = is_iso(cpath)
            complete = True; note = ""
            if iso and not has_moov(cpath):
                complete = False; note = "copy has no index either"
            if rel in full_size and csize < full_size[rel]:
                complete = False; note = "copy shorter than the original length %d" % full_size[rel]
            out.append([rel, kind, size, crel, csize, conf, evidence, "yes" if complete else "no", note])
        except OSError as e:
            out.append([rel, kind, size, crel, csize, "error", str(e), "", ""])

with open(OUT, "w", newline="") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["damaged", "kind", "damaged_size", "copy", "copy_size", "confidence", "evidence", "copy_complete", "note"])
    w.writerows(out)
print("damaged", len(damaged), "with a copy", len({r[0] for r in out}),
      "complete", len({r[0] for r in out if r[7] == "yes"}))
