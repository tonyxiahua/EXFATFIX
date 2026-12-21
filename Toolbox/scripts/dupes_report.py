#!/usr/bin/python3
"""
dupes_report.py - turn dupes_find.py's groups.jsonl into the reports for the user (Chinese).  Writes only report files.

  dupes_report.py INDEX.tsv GROUPS.jsonl REPORT_DIR

  REPORT_DIR/重复的文件_清单.csv      one row per group of identical files
  REPORT_DIR/重复的文件夹_清单.csv    one row per pair of folders that hold copies of the same files
  REPORT_DIR/重复的文件_说明.txt      the summary to read first

Folder pairs: for two copies a/x/y/F and b/x/y/F the copied folder is "x" (the top of the common trailing folders),
so the pair is (a/x, b/x).  Copies with no common trailing folder pair their parent folders.  "All of A is in B" counts
only files of 1 MiB or more (the ones that were compared), from the index.
"""
import os, sys, json, csv, time, collections, re

index, groups_p, rep = sys.argv[1:4]
MIB = 1 << 20
BUNDLE = re.compile(r"\.(photoslibrary|lrdata|lrcat-data|app|fcpbundle|imovielibrary|tvlibrary|musiclibrary|bundle|"
                    r"framework|aplibrary|migratedphotolibrary|photolibrary)/", re.I)
now = time.strftime("%Y-%m-%d %H:%M")


def gb(n):
    return "%.2f" % (n / 1e9)


def where(p):
    if p.startswith("_Recovered_Trash_from_Expansion/"):
        return "（从废纸篓找回的）"
    if p.startswith("_Recovered_from_FreeSpace/"):
        return "（从空闲区找回的）"
    return ""


# ---- per-folder totals of the compared files (>= 1 MiB, same filters as dupes_find.py), counted for every ancestor
tot_n = collections.Counter(); tot_b = collections.Counter(); root_loose = 0
with open(index, encoding="utf-8", errors="surrogateescape") as fh:
    next(fh)
    for l in fh:
        s, mt, bt, ino, nl, path = l.rstrip("\n").split("\t", 5)
        s = int(s)
        if s < MIB or path.startswith("_Recovered_from_FreeSpace/carved/") or os.path.basename(path).startswith("._") \
                or BUNDLE.search(path + "/"):
            continue
        parts = path.split("/")[:-1]
        if not parts:
            root_loose += 1
        for k in range(len(parts) + 1):
            d = "/".join(parts[:k])
            tot_n[d] += 1; tot_b[d] += s

groups = [json.loads(l) for l in open(groups_p, encoding="utf-8", errors="surrogateescape")]

# ---- file list
os.makedirs(rep, exist_ok=True)
MAXCOL = 4
with open(os.path.join(rep, "重复的文件_清单.csv.part"), "w", encoding="utf-8-sig", newline="") as fo:
    w = csv.writer(fo)
    w.writerow(["组号", "文件名", "每份大小(GB)", "份数", "多出来的几份共占(GB)", "怎么比对的"] +
               ["位置%d" % (k + 1) for k in range(MAXCOL)] + ["更多位置"])
    for n, g in enumerate(groups, 1):
        names = sorted(set(os.path.basename(f["path"]) for f in g["files"]))
        how = "整个文件从头到尾比对一致" if g["method"] == "whole" else "抽样比对一致（开头 4MB、结尾 4MB、中间均匀 16 处各 1MB）"
        locs = [f["path"] + where(f["path"]) for f in g["files"]]
        w.writerow([n, " / ".join(names), gb(g["size"]), g["copies"], gb(g["size"] * (g["copies"] - 1)), how] +
                   (locs + [""] * MAXCOL)[:MAXCOL] + ["\n".join(locs[MAXCOL:])])
os.rename(os.path.join(rep, "重复的文件_清单.csv.part"), os.path.join(rep, "重复的文件_清单.csv"))


# ---- folder pairs
def pair_of(pa, pb):
    da, db = pa.split("/")[:-1], pb.split("/")[:-1]
    if da == db:  # two copies in one folder
        return "/".join(da), "/".join(db)
    k = 0
    while k < min(len(da), len(db)) and da[len(da) - 1 - k] == db[len(db) - 1 - k]:
        k += 1
    if k:  # copied folder = top of the common trailing folders
        ra, rb = "/".join(da[:len(da) - k + 1]), "/".join(db[:len(db) - k + 1])
    else:
        ra, rb = "/".join(da), "/".join(db)
    return (ra, rb) if ra <= rb else (rb, ra)


pair_n = collections.Counter(); pair_b = collections.Counter(); pair_files = collections.defaultdict(set)
for g in groups:
    fs = g["files"]
    for i in range(len(fs)):
        for j in range(i + 1, len(fs)):
            a, b = pair_of(fs[i]["path"], fs[j]["path"])
            pair_n[(a, b)] += 1; pair_b[(a, b)] += g["size"]
            pair_files[(a, b)].add(fs[i]["path"]); pair_files[(a, b)].add(fs[j]["path"])


def inside(path, d):
    return d == "" or path.startswith(d + "/")


def only_in(p, d, other):
    """p is in folder d, and not in `other` when `other` is a sub-folder of d"""
    if d == "":
        return "/" not in p
    return inside(p, d) and not (other != d and other.startswith(d + "/" if d else "") and inside(p, other))


def total(d, other):
    if d == "":  # the root stands for the loose files lying at the top of the disk
        return root_loose
    return tot_n[d] - (tot_n[other] if other != d and other.startswith(d + "/" if d else "") else 0)


rows = []
for (a, b), nb in pair_b.items():
    if a == b:
        fa = fb = ta = tb = 0
        kind = "同一个文件夹里有两份"
    else:
        fa = sum(1 for p in pair_files[(a, b)] if only_in(p, a, b))
        fb = sum(1 for p in pair_files[(a, b)] if only_in(p, b, a))
        ta, tb = total(a, b), total(b, a)
        if ta and fa >= ta and tb and fb >= tb:
            kind = "两边完全一样"
        elif ta and fa >= ta:
            kind = "左边的每个文件，右边都有一份"
        elif tb and fb >= tb:
            kind = "右边的每个文件，左边都有一份"
        else:
            kind = "部分重复"
    rows.append((nb, a, b, pair_n[(a, b)], kind, fa, fb, ta, tb))
rows.sort(key=lambda r: -r[0])
with open(os.path.join(rep, "重复的文件夹_清单.csv.part"), "w", encoding="utf-8-sig", newline="") as fo:
    w = csv.writer(fo)
    w.writerow(["重复的量(GB)", "文件夹 A", "文件夹 B", "相同的文件(份)", "关系",
                "A 里 1MB 以上的文件数", "其中在 B 里也有的", "B 里 1MB 以上的文件数", "其中在 A 里也有的"])
    for nb, a, b, n, kind, fa, fb, ta, tb in rows:
        w.writerow([gb(nb), (a or "（Rescue 最上层散放的文件）") + where(a + "/"), (b or "（Rescue 最上层散放的文件）") + where(b + "/"), n, kind,
                    ta, fa, tb, fb])
os.rename(os.path.join(rep, "重复的文件夹_清单.csv.part"), os.path.join(rep, "重复的文件夹_清单.csv"))

# ---- summary text
extra = sum(g["size"] * (g["copies"] - 1) for g in groups)
nfiles = sum(g["copies"] for g in groups)
whole = sum(1 for g in groups if g["method"] == "whole")
T = "_Recovered_Trash_from_Expansion/"
trash_extra = sum(g["size"] * sum(1 for f in g["files"] if f["path"].startswith(T)) for g in groups
                  if any(not f["path"].startswith(T) for f in g["files"]))
L = ["Rescue 硬盘上重复的文件（说明）", "写于 %s" % now, "",
     "只是查找，没有删除或移动任何文件。",
     "比对方法：先找大小完全相同的文件，再比对内容。小于 24MB 的文件整个比对；更大的文件比对开头 4MB、结尾 4MB 和中间均匀分布的 16 处"
     "（每处 1MB）——大小一字节不差、这些地方又全部一样，几乎可以肯定是同一个文件。真要删之前，告诉我删哪一份，我会先把两份从头到尾完整比对一遍。",
     "只看了 1MB 以上的文件；没有算进来的：_Recovered_from_FreeSpace/carved 里认不出的数据块、照片图库和 Lightroom 目录这类“包”里面的文件"
     "（包里的东西不能单独删）。",
     "",
     "结果：%d 组相同的文件，共 %d 个文件；多出来的那几份一共占 %s GB。" % (len(groups), nfiles, gb(extra)),
     "",
     "一、按文件夹看（重复最多的在前面；完整列表在 重复的文件夹_清单.csv。“完全一样”“每个文件都有一份”只算 1MB 以上的文件）"]
shown = 0
for nb, a, b, n, kind, fa, fb, ta, tb in rows:
    if shown >= 40 or nb < 1e9 and shown >= 15:
        break
    A = (a or "（Rescue 最上层散放的文件）") + where(a + "/"); B = (b or "（Rescue 最上层散放的文件）") + where(b + "/")
    if a == b:
        L.append("  ● %s：同一个文件夹里有两份的文件 %d 个，多占 %s GB" % (A, n, gb(nb)))
    else:
        L.append("  ● %s  ⇄  %s：相同的文件 %d 个，%s GB；%s" % (A, B, n, gb(nb), kind))
    shown += 1
L += ["", "二、每一组相同的文件在哪里：重复的文件_清单.csv（用 Numbers 或 Excel 打开；“位置1”是建立时间最早的那一份）", ""]
if trash_extra:
    L.append("另外：“从废纸篓找回的”文件里（_Recovered_Trash_from_Expansion），有 %s GB 在别的文件夹里已经有一模一样的一份。" % gb(trash_extra))
with open(os.path.join(rep, "重复的文件_说明.txt"), "w", encoding="utf-8") as fo:
    fo.write("\n".join(L) + "\n")
print("groups", len(groups), "files", nfiles, "extra GB", gb(extra), "whole-file groups", whole, "folder pairs", len(rows))
print("\n".join(L[:60]))
