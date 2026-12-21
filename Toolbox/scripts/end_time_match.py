#!/usr/bin/python3
"""
end_time_match.py - read-only matcher; writes only a plan for assemble.py.  For missing 0-byte videos of a folder whose
file times carry only the END of the recording (creation time == modification time, as this Sony camera writes them),
find the complete carved video (carved/, with its index) whose recording end (mvhd creation + duration) equals the
0-byte file's modification time plus one fixed shift for the whole folder (camera clock vs file times), within 2 s.
restore2.py wanted start AND end to fit for a single video, so these were never matched.

  end_time_match.py FOLDER SHIFT_SECONDS PLAN.tsv [--name-re REGEX]

Only one-to-one matches go into the plan (MOVE: the carved file is renamed to its original name under restored/;
no copy).  A file or a target with more than one partner is listed as AMBIGUOUS on stdout and left out.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, csv, re, struct, unicodedata, collections, argparse, datetime

ap = argparse.ArgumentParser()
ap.add_argument("folder"); ap.add_argument("shift", type=int); ap.add_argument("plan")
ap.add_argument("--name-re", default="")
A = ap.parse_args()
W = RP.WORK; LG = W + "/logs"; RR = RP.RECOVERED
csv.field_size_limit(1 << 30)


def nfc(s):
    return unicodedata.normalize("NFC", s)


# targets: missing 0-byte videos of the folder (zero list) with their times (copy manifest)
rows = list(csv.reader(open(W + "/报告/0字节文件清单.csv", encoding="utf-8-sig")))
h = rows[0]; iR, iP = h.index("现在的结果"), h.index("文件（Expansion 上的路径）")
want = {}
for r in rows[1:]:
    cat = r[iR].split("（")[0].split("：")[0].split("；")[0]
    p = nfc(r[iP])
    if cat in ("没找到", "没放") and p.startswith(nfc(A.folder) + "/") and os.path.splitext(p)[1].lower() in (".mp4", ".mov") \
            and (not A.name_re or re.search(A.name_re, os.path.basename(p))):
        want[p] = cat
T = {}
with open(LG + "/copy_main.manifest.tsv", encoding="utf-8", errors="surrogateescape") as f:
    hh = f.readline().rstrip("\n").split("\t")
    iRel, iD, iM, iB, iS = hh.index("relpath"), hh.index("dst_relpath"), hh.index("mtime"), hh.index("birthtime"), hh.index("size")
    for line in f:
        p = line.rstrip("\n").split("\t")
        if nfc(p[iRel]) in want and p[iS] == "0":
            T[nfc(p[iRel])] = dict(rel=p[iD] or p[iRel], mtime=int(p[iM]), birth=int(p[iB]))
print("targets:", len(T), " with creation == modification time:", sum(1 for t in T.values() if t["birth"] == t["mtime"]))

# candidates: complete carved videos (index inside) that are still in carved/
C = []
for r in csv.DictReader(open(LG + "/carve1/carve1.manifest.tsv", encoding="utf-8", errors="surrogateescape"), delimiter="\t"):
    if r["type"] != "isobmff" or not r["dst"].startswith("carved/"):
        continue
    m = re.search(r"boxes ([^;]+)", r["notes"])
    if not m or "moov:" not in m.group(1):
        continue
    path = os.path.join(RR, r["dst"])
    if not os.path.isfile(path):
        continue
    off = 0; mo = ms = None
    for part in m.group(1).split(","):
        name, sz = part.rsplit(":", 1); sz = int(sz)
        if name == "moov":
            mo, ms = off, sz; break
        off += sz
    if mo is None:
        continue
    try:
        with open(path, "rb") as f:
            f.seek(mo); b = f.read(min(ms, 4096))
        if b[4:8] != b"moov":
            continue
        o = 8
        while o + 8 <= len(b):
            sz, t = struct.unpack(">I4s", b[o:o + 8])
            if t == b"mvhd":
                v = b[o + 8]
                if v == 0:
                    ct, mt, ts, du = struct.unpack(">IIII", b[o + 12:o + 28])
                else:
                    ct, mt, ts, du = struct.unpack(">QQIQ", b[o + 12:o + 40])
                C.append(dict(path=path, dst=r["dst"], size=os.path.getsize(path), created=ct - 2082844800,
                              seconds=du / ts if ts else 0, brand=r["notes"].split("brand ")[-1].split(";")[0]))
                break
            if sz < 8:
                break
            o += sz
    except OSError:
        continue
print("complete carved videos still in carved/:", len(C))

pairs = collections.defaultdict(list); back = collections.defaultdict(list)
for k, t in T.items():
    for c in C:
        end = c["created"] + c["seconds"]
        if abs(end - (t["mtime"] + A.shift)) <= 2:
            pairs[k].append(c); back[c["path"]].append(k)
n = 0
with open(A.plan, "w", encoding="utf-8") as f:
    f.write("dest\taction\tparts\tsize\tmtime\tctime\tevidence\n")
    for k in sorted(T):
        t = T[k]; cs = pairs.get(k, [])
        if not cs:
            print("NO_MATCH  ", k); continue
        if len(cs) > 1 or len(back[cs[0]["path"]]) > 1:
            print("AMBIGUOUS ", k, [c["dst"] for c in cs], [back[c["path"]] for c in cs]); continue
        c = cs[0]; end = c["created"] + c["seconds"]
        ev = ("complete carved video %s (brand %s; index inside): recording %s UTC + %.3f s ends %s UTC = the 0-byte file's "
              "modification time %s + %d s (one shift for the whole folder; this camera writes creation time = modification "
              "time = end of recording), off by %.2f s; the only candidate, and no other target fits it") % (
            c["dst"], c["brand"], datetime.datetime.utcfromtimestamp(c["created"]).strftime("%Y-%m-%d %H:%M:%S"), c["seconds"],
            datetime.datetime.utcfromtimestamp(end).strftime("%H:%M:%S.%f")[:-4],
            datetime.datetime.fromtimestamp(t["mtime"]).strftime("%Y-%m-%d %H:%M:%S"), A.shift, end - t["mtime"] - A.shift)
        f.write("\t".join((t["rel"], "MOVE", c["path"], str(c["size"]), str(t["mtime"]), str(t["birth"]), ev)) + "\n"); n += 1
print("one-to-one matches written to the plan:", n)
