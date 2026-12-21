#!/usr/bin/python3
"""
ghost_match.py - what the free-space recovery found WITHOUT a file name (carved / chain items: video, audio, photos),
sorted out against the main copy: an item byte-for-byte equal to a file already on Rescue is a duplicate; every other
item is described by its camera and recording date (RED clips by the clip name in their header, everything else by
exiftool), so that the 23 ghost folders (folders whose file records are gone) can be checked against them.
Read-only except OUT_CSV.

  ghost_match.py CARVE_MANIFEST.tsv COPY_MANIFEST.tsv RECOVERED_ROOT OUT_CSV
"""
import os, sys, csv, json, re, subprocess, collections

CM, MM, RR, OUT = sys.argv[1:5]
csv.field_size_limit(1 << 30)
MEDIA = {"isobmff", "r3d", "riff", "raf", "tiff", "jpeg"}

mirror_sha = set(); mirror_name = collections.defaultdict(list)
with open(MM, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t"); iS, iP, iZ = h.index("sha256"), h.index("relpath"), h.index("size")
    for line in f:
        p = line.rstrip("\n").split("\t")
        if p[iS]:
            mirror_sha.add(p[iS])
        if p[iZ] != "0":
            mirror_name[p[iP].rsplit("/", 1)[-1].lower()].append(p[iP])

items = []
for r in csv.DictReader(open(CM, encoding="utf-8", errors="surrogateescape"), delimiter="\t"):
    if r["kind"] not in ("carved", "chain") or r["type"] not in MEDIA or r["status"] != "OK":
        continue
    path = os.path.join(RR, r["dst"])
    if not os.path.isfile(path):
        continue                                   # moved on since (e.g. put back as a restored file)
    items.append(dict(r, path=path))

dup = [it for it in items if it["sha256"] in mirror_sha]
new = [it for it in items if it["sha256"] not in mirror_sha]

# exiftool on the new non-RED items, in batches
meta = {}
todo = [it["path"] for it in new if it["type"] != "r3d"]
TAGS = ["-Make", "-Model", "-CreateDate", "-DateTimeOriginal", "-MediaCreateDate", "-Duration#", "-ImageSize",
        "-Originator", "-OriginationDate", "-OriginationTime", "-Encoder", "-CompressorName", "-AndroidModel"]
for i in range(0, len(todo), 200):
    r = subprocess.run(["exiftool", "-j", "-fast2", "-q", "-q"] + TAGS + todo[i:i + 200],
                       capture_output=True, text=True, errors="surrogateescape")
    try:
        for d in json.loads(r.stdout or "[]"):
            meta[d["SourceFile"]] = d
    except ValueError:
        pass

rows = []
for it in new:
    d = meta.get(it["path"], {})
    if it["type"] == "r3d":
        m = re.match(r"(A\d{3})_([A-Z]\d{3})_(\d{2})(\d{2})", it["hint"] or "")
        cam = "RED"; date = "%s-%s" % (m.group(3), m.group(4)) if m else ""
        clip = (it["hint"] or "")
        known = mirror_name.get(clip.lower(), [])
    else:
        cam = " ".join(x for x in (d.get("Make"), d.get("Model") or d.get("AndroidModel"), d.get("Originator"),
                                   d.get("Encoder") if not d.get("Model") else None) if x) or "?"
        date = (d.get("DateTimeOriginal") or d.get("CreateDate") or d.get("MediaCreateDate") or
                ("%s %s" % (d.get("OriginationDate"), d.get("OriginationTime", "")) if d.get("OriginationDate") else ""))
        date = str(date).replace(":", "-", 2)[:19]
        clip = ""; known = []
    rows.append([cam, date, it["type"], it["kind"], it["bytes"], d.get("Duration", ""), d.get("ImageSize", ""),
                 clip, "; ".join(known[:2]), os.path.relpath(it["path"], RR), it["notes"][:120]])
rows.sort(key=lambda x: (x[0], x[1]))
with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["相机", "拍摄时间", "类型", "怎么找到的", "大小（字节）", "时长（秒）", "画面尺寸", "RED 片段名",
                "主拷贝里同名的文件（内容不同）", "现在放在哪里（_Recovered_from_FreeSpace 下）", "备注"])
    w.writerows(rows)
print("items:", len(items), "same as a file on Rescue:", len(dup), "not on Rescue:", len(new),
      "(%.1f GB)" % (sum(int(it["bytes"]) for it in new) / 1e9))
g = collections.Counter(); gb = collections.Counter()
for x in rows:
    k = (x[0][:40], x[1][:7] if x[0] != "RED" else x[1], x[2])
    g[k] += 1; gb[k] += int(x[4])
for k, v in sorted(g.items(), key=lambda kv: -gb[kv[0]])[:60]:
    print("%5d %8.1f GB  %s" % (v, gb[k] / 1e9, k))
