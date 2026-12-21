#!/usr/bin/python3
"""
dupes_safe.py - from the whole-file comparison (dupes_verify.py), work out which copies can be deleted without losing
anything, and write the lists for the user (Chinese).  Read-only on the disk it looks at; writes only into OUT_DIR.

  dupes_safe.py VERIFIED.jsonl INDEX.tsv OUT_DIR

  VERIFIED.jsonl  from dupes_verify.py ("same" = lists of files whose whole content is identical)
  INDEX.tsv       the mirror_index.py output the duplicate search used (to pick candidate folders)
  OUT_DIR         decisions.jsonl (every candidate folder and its verdict), folders.jsonl, files.jsonl,
                  summary.json, and report/ with the files for the user

Rules
- A whole folder D is offered only if it is an exact copy of a folder K, or K holds a copy of every file in D under
  the same folder name; neither contains the other; and every file in D, walked on the disk now (all sizes, AppleDouble
  files too), has an identical copy that stays: the file at the same place in K (compared whole), or another copy of the
  same content (whole-file comparison).  A 0-byte or cut-short file in D whose counterpart in K is the same bytes plus
  more counts as covered.  .DS_Store (Finder window settings) and my own _无法恢复的文件.txt are not counted.
- Folders are taken biggest first.  A folder is skipped if it holds a copy that an already chosen deletion relies on.
- Then each group of identical files that still has 2+ copies keeps one (a copy a chosen deletion relies on, else the
  best place by rank()) and offers the rest.
- Never offered: anything inside the folders in $DUPES_ARCHIVES (colon separated, default SteamLibrary - whole-disk
  backups, game libraries: their
  internal copies belong to the programs), or inside an app/library package.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, re, time, stat, hashlib, fcntl, collections, unicodedata, datetime

ROOT = RP.DEST
MIB = 1 << 20
F_NOCACHE = 48
BUNDLE = re.compile(r"\.(photoslibrary|lrdata|lrcat-data|app|fcpbundle|imovielibrary|tvlibrary|musiclibrary|bundle|"
                    r"framework|aplibrary|migratedphotolibrary|photolibrary)/", re.I)
ARCHIVES = tuple(x.strip("/") + "/" for x in os.environ.get("DUPES_ARCHIVES", "SteamLibrary").split(":") if x.strip("/"))
OUR_NOTE = "_无法恢复的文件.txt"
LOW = [  # (pattern, weight, why a copy here is the one to delete)
    (re.compile(r"^_Recovered_Trash"), 60, "这一份是从坏盘的废纸篓里找回的"),
    (re.compile(r"^_Recovered_from_FreeSpace/"), 55, "这一份是从空闲区找回的"),
    (re.compile(r"^Downloads/"), 40, "这一份在“下载”（Downloads）文件夹里"),
    (re.compile(r"^Repairit "), 40, "这一份在修复软件 Repairit 输出的文件夹里"),
    (re.compile(r"(^|/)未命名文件夹[^/]*/"), 35, "这一份在“未命名文件夹”里"),
    (re.compile(r"(^|/)用所选项目新建的文件夹[^/]*/"), 30, "这一份在“用所选项目新建的文件夹”里"),
    (re.compile(r"副本|(^|[ _(])copy([ _.)]|$)", re.I), 15, "这一份的名字里有“副本/copy”"),
    (re.compile(r"( \d{1,2}|\(\d{1,2}\))(\.[^./]+)?$"), 10, "这一份的名字后面多了编号"),
]
DATE = re.compile(r"^(\d{4})_(\d{2})_(\d{2})")

verified_p, index_p, out = sys.argv[1:4]
os.makedirs(os.path.join(out, "report"), exist_ok=True)
t_start = time.time()


def nfc(s):
    return unicodedata.normalize("NFC", s)


def inside(path, d):
    return d == "" or path == d or path.startswith(d + "/")


def eligible(path, size):  # the files the duplicate search looked at
    return size >= MIB and not path.startswith("_Recovered_from_FreeSpace/carved/") and \
        not os.path.basename(path).startswith("._") and not BUNDLE.search(path + "/")


# ---- whole-file comparison results
members, cid_of, rec, odd, gone = [], {}, {}, [], []
for l in open(verified_p, encoding="utf-8", errors="surrogateescape"):
    try:
        g = json.loads(l)
    except ValueError:
        continue
    for s in g["same"]:
        cid = len(members); members.append([f["path"] for f in s])
        for f in s:
            cid_of[f["path"]] = cid; rec[f["path"]] = f
    odd += g["odd"]; gone += g["gone"]
size_of = {cid: rec[m[0]]["size"] for cid, m in enumerate(members)}


def low_of(path):
    sc, why = 0, []
    if "/" not in path:
        sc += 30; why.append("这一份散放在 Rescue 最上层")
    for rx, w, t in LOW:
        if rx.search(path):
            sc += w; why.append(t)
    return sc, why


def rank(path):
    """smaller = better copy to keep"""
    f = rec.get(path, {})
    sc, _ = low_of(path)
    m = DATE.match(path)
    if m and f.get("mtime"):
        try:
            d0 = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            d1 = datetime.date.fromtimestamp(f["mtime"])
            if abs((d1 - d0).days) <= 1:
                sc -= 5
        except ValueError:
            pass
    return (sc, path.count("/"), f.get("birthtime", 0), path)


def why_keep(dele, keep):
    a, b = rank(dele), rank(keep)
    if a[0] != b[0]:
        _, wd = low_of(dele)
        _, wk = low_of(keep)
        w = [t for t in wd if t not in wk]
        if w:
            return "；".join(w)
        return "留下的那一份所在文件夹的日期和拍摄日期对得上"
    if a[1] != b[1]:
        return "留下的那一份在更上层的文件夹里"
    if a[2] != b[2]:
        return "留下的那一份建立得更早"
    return "两份完全一样，留哪一份都行"


# ---- per-folder totals of the files the duplicate search looked at (from the index)
idx = {}; tot_n = collections.Counter()
with open(index_p, encoding="utf-8", errors="surrogateescape") as fh:
    next(fh)
    for l in fh:
        s, mt, bt, ino, nl, path = l.rstrip("\n").split("\t", 5)
        s = int(s)
        if not eligible(path, s):
            continue
        idx[path] = (s, int(mt))
        parts = path.split("/")[:-1]
        for k in range(1, len(parts) + 1):
            tot_n["/".join(parts[:k])] += 1


def pair_of(pa, pb):  # same as dupes_report.py
    da, db = pa.split("/")[:-1], pb.split("/")[:-1]
    if da == db:
        return "/".join(da), "/".join(db)
    k = 0
    while k < min(len(da), len(db)) and da[len(da) - 1 - k] == db[len(db) - 1 - k]:
        k += 1
    if k:
        ra, rb = "/".join(da[:len(da) - k + 1]), "/".join(db[:len(db) - k + 1])
    else:
        ra, rb = "/".join(da), "/".join(db)
    return (ra, rb) if ra <= rb else (rb, ra)


pair_files = collections.defaultdict(set); pair_b = collections.Counter()
for cid, m in enumerate(members):
    for i in range(len(m)):
        for j in range(i + 1, len(m)):
            a, b = pair_of(m[i], m[j])
            pair_files[(a, b)].update((m[i], m[j])); pair_b[(a, b)] += size_of[cid]


def folder_rank(d):
    sc, _ = low_of(d + "/x")
    try:
        bt = os.lstat(os.path.join(ROOT, d)).st_birthtime
    except (OSError, AttributeError):
        bt = 0
    return (sc, d.count("/"), bt, d)


cands = []
for (a, b), nb in pair_b.items():
    if a == b or a == "" or b == "" or inside(a, b) or inside(b, a):
        continue
    fa = sum(1 for p in pair_files[(a, b)] if inside(p, a))
    fb = sum(1 for p in pair_files[(a, b)] if inside(p, b))
    ta, tb = tot_n[a], tot_n[b]
    sub_a, sub_b = bool(ta) and fa >= ta, bool(tb) and fb >= tb
    same_name = nfc(os.path.basename(a)).casefold() == nfc(os.path.basename(b)).casefold()
    if sub_a and sub_b:
        D, K = (a, b) if folder_rank(a) > folder_rank(b) else (b, a); kind = "两边完全一样"
    elif sub_a and same_name:
        D, K = a, b; kind = "这边的每个文件那边都有"
    elif sub_b and same_name:
        D, K = b, a; kind = "这边的每个文件那边都有"
    else:
        continue
    if D.startswith(ARCHIVES) or BUNDLE.search(D + "/"):
        continue
    cands.append((nb, D, K, kind))
cands.sort(key=lambda c: (-c[0], c[1]))


# ---- checking one folder on the disk
def lst(p):
    try:
        return os.lstat(os.path.join(ROOT, p))
    except OSError:
        return None


def h_prefix(p, n):
    fd = os.open(os.path.join(ROOT, p), os.O_RDONLY)
    try:
        try:
            fcntl.fcntl(fd, F_NOCACHE, 1)
        except OSError:
            pass
        h = hashlib.blake2b(digest_size=32); off = 0
        while off < n:
            b = os.pread(fd, min(16 * MIB, n - off), off)
            if not b:
                raise OSError("short read")
            h.update(b); off += len(b)
        return h.hexdigest()
    finally:
        os.close(fd)


def same_prefix(p, c, n):
    return n == 0 or h_prefix(p, n) == h_prefix(c, n)


deleted, relied = [], set()


def in_deleted(q):
    return any(inside(q, d) for d in deleted)


def verify(D, K):
    r = {"delete": D, "keep": K, "files": 0, "bytes": 0, "covered_elsewhere": 0, "shorter_here": [], "minor": [],
         "problems": [], "relies": []}
    base = os.path.join(ROOT, D)
    for dirpath, dirnames, filenames in os.walk(base):
        names = list(filenames) + [d for d in dirnames if os.path.islink(os.path.join(dirpath, d))]
        for name in names:
            full = os.path.join(dirpath, name)
            p = os.path.relpath(full, ROOT); rel = os.path.relpath(full, base); c = K + "/" + rel
            st = os.lstat(full)
            r["files"] += 1
            if stat.S_ISREG(st.st_mode):
                r["bytes"] += st.st_size
            if name == ".DS_Store":
                r["minor"].append([p, "Finder 的窗口设置"]); continue
            if name == OUR_NOTE and "/" not in rel:
                r["minor"].append([p, "我放的“无法恢复”说明"]); continue
            cst = lst(c)
            if stat.S_ISLNK(st.st_mode):
                if cst and stat.S_ISLNK(cst.st_mode) and os.readlink(full) == os.readlink(os.path.join(ROOT, c)) \
                        and not in_deleted(c):
                    r["relies"].append(c)
                else:
                    r["problems"].append([p, "快捷方式，另一边没有一样的"])
                continue
            if not stat.S_ISREG(st.st_mode):
                r["problems"].append([p, "特殊文件"]); continue
            # 1) the whole-file comparison already knows this content
            cid = cid_of.get(p)
            if cid is not None and rec[p]["size"] == st.st_size and rec[p]["mtime"] == int(st.st_mtime):
                alive = [q for q in members[cid] if not inside(q, D) and not in_deleted(q)]
                if c in alive:
                    r["relies"].append(c)
                elif alive:
                    r["relies"].append(min(alive, key=rank)); r["covered_elsewhere"] += 1
                else:
                    r["problems"].append([p, "一模一样的另一份也在要删的地方"])
                continue
            # 2) searched before and nothing else has this content
            if eligible(p, st.st_size) and idx.get(p) == (st.st_size, int(st.st_mtime)):
                r["problems"].append([p, "别处没有一模一样的一份"]); continue
            # 3) compare with the file at the same place in K
            if cst is None or not stat.S_ISREG(cst.st_mode) or in_deleted(c):
                if name.startswith("._"):
                    r["minor"].append([p, "Finder 附加信息文件，另一边没有"])
                elif st.st_size == 0:
                    r["minor"].append([p, "0 字节的空文件，另一边没有"])
                else:
                    r["problems"].append([p, "另一边没有这个文件"])
                continue
            try:
                if st.st_size == cst.st_size and same_prefix(p, c, st.st_size):
                    r["relies"].append(c)
                elif st.st_size < cst.st_size and same_prefix(p, c, st.st_size):
                    r["shorter_here"].append(p); r["relies"].append(c)
                elif name.startswith("._"):
                    r["minor"].append([p, "Finder 附加信息和另一边不一样"])
                else:
                    r["problems"].append([p, "和另一边同名的文件不一样"])
            except OSError as e:
                r["problems"].append([p, "读取出错：%s" % e])
    return r


dec_f = open(os.path.join(out, "decisions.jsonl"), "w", encoding="utf-8", errors="surrogateescape")
chosen = []
for nb, D, K, kind in cands:
    why = None
    if in_deleted(D):
        why = "already inside a folder chosen for deletion"
    elif any(inside(x, D) for x in deleted):
        why = "holds a folder already chosen for deletion"
    elif in_deleted(K):
        why = "the other copy is inside a folder chosen for deletion"
    elif any(inside(q, D) for q in relied):
        why = "holds a copy that a chosen deletion relies on"
    if why:
        dec_f.write(json.dumps({"delete": D, "keep": K, "dup_bytes": nb, "verdict": "skip", "why": why},
                               ensure_ascii=False) + "\n")
        continue
    r = verify(D, K)
    r["kind"] = kind; r["dup_bytes"] = nb
    if r["problems"]:
        dec_f.write(json.dumps(dict(r, verdict="not safe", relies=len(r["relies"]), problems=r["problems"][:50],
                                    n_problems=len(r["problems"])), ensure_ascii=False) + "\n")
        continue
    dec_f.write(json.dumps(dict(r, verdict="SAFE", relies=len(r["relies"])), ensure_ascii=False) + "\n")
    chosen.append(r); deleted.append(D); relied.update(r["relies"])
dec_f.close()

# ---- single files
files = []; archive_bytes = 0
for cid, m in enumerate(members):
    alive = [q for q in m if not in_deleted(q)]
    cand = [q for q in alive if not q.startswith(ARCHIVES)]
    if len(alive) >= 2 and len(cand) < 2:
        archive_bytes += size_of[cid] * (len(alive) - 1)
    if len(cand) < 2:
        continue
    best = min(cand, key=rank)  # the best-placed copy always stays, and so does every copy a deletion relies on
    keepers = set(q for q in cand if q in relied) | {best}
    for q in cand:
        if q not in keepers:
            files.append({"delete": q, "keep": best, "size": size_of[cid], "why": why_keep(q, best)})
    relied.add(best)
files.sort(key=lambda f: (-f["size"], f["delete"]))

with open(os.path.join(out, "folders.jsonl"), "w", encoding="utf-8", errors="surrogateescape") as fo:
    for r in chosen:
        fo.write(json.dumps(dict(r, relies=len(r["relies"])), ensure_ascii=False) + "\n")
with open(os.path.join(out, "files.jsonl"), "w", encoding="utf-8", errors="surrogateescape") as fo:
    for f in files:
        fo.write(json.dumps(f, ensure_ascii=False) + "\n")
summ = {"confirmed_groups": len(members), "confirmed_files": sum(len(m) for m in members),
        "extra_bytes": sum(size_of[c] * (len(m) - 1) for c, m in enumerate(members)),
        "odd_files": len(odd), "gone_files": len(gone),
        "folders": len(chosen), "folder_bytes": sum(r["bytes"] for r in chosen),
        "files": len(files), "file_bytes": sum(f["size"] for f in files), "archive_internal_bytes": archive_bytes,
        "secs": round(time.time() - t_start)}
json.dump(summ, open(os.path.join(out, "summary.json"), "w"), indent=1)
print(json.dumps(summ))
