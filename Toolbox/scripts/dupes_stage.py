#!/usr/bin/python3
"""
dupes_stage.py - move the copies that dupes_safe.py found safe to delete into one folder on the same disk, keeping
their original folder paths inside it, so the user can delete them in one go in Finder.  Nothing is deleted.

  dupes_stage.py stage SAFE_OUT_DIR VERIFIED.jsonl STAGE_DIR LOG.tsv [--root R] [--apply]
  dupes_stage.py undo LOG.tsv [--root R] [--apply]

Without --apply it only checks and says what it would move: nothing is moved.

stage: for every folder in folders.jsonl and every file in files.jsonl (paths relative to the root):
  - the item and its kept copy must exist now; a file and its kept copy must still have the size and mtime the
    whole-file comparison saw (folders: re-run dupes_safe.py + dupes_safe_check.py right before staging);
  - the item must be on the same disk as STAGE_DIR (a rename, so nothing is copied) and STAGE_DIR/<path> must be free;
  - os.rename; a Finder companion "._name" lying next to the item goes along;
  - one log line per move: time, kind, original, staged, kept copy, bytes.
  Then writes STAGE_DIR/说明.txt and STAGE_DIR/清单.csv for the user.
undo: moves every logged item back, newest first, only where the original path is free.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, csv, time, stat

args = sys.argv[1:]
root = RP.DEST
if "--root" in args:
    i = args.index("--root"); root = args[i + 1]; del args[i:i + 2]
dry = "--apply" not in args
args = [a for a in args if a not in ("--dry-run", "--apply")]
mode = args[0]


def A(p):
    return os.path.join(root, p)


def companion(p):
    d, n = os.path.split(p)
    return os.path.join(d, "._" + n) if not n.startswith("._") else None


def log_line(fo, kind, orig, staged, keep, nbytes):
    fo.write("\t".join([time.strftime("%Y-%m-%d %H:%M:%S"), kind, orig, staged, keep, str(nbytes)]) + "\n")
    fo.flush()


if mode == "stage":
    safe, verified_p, stage_dir, log_p = args[1:5]
    folders = [json.loads(l) for l in open(os.path.join(safe, "folders.jsonl"), encoding="utf-8", errors="surrogateescape")]
    files = [json.loads(l) for l in open(os.path.join(safe, "files.jsonl"), encoding="utf-8", errors="surrogateescape")]
    rec = {}
    for l in open(verified_p, encoding="utf-8", errors="surrogateescape"):
        g = json.loads(l)
        for s in g["same"]:
            for f in s:
                rec[f["path"]] = (f["size"], f["mtime"])
    stage_rel = os.path.relpath(stage_dir, root)
    assert not stage_rel.startswith(".."), "the staging folder must be inside the root"
    dev = os.lstat(root).st_dev
    items = [("folder", r["delete"], r["keep"], r["bytes"]) for r in folders] + \
            [("file", f["delete"], f["keep"], f["size"]) for f in files]
    bad = []
    paths = sorted(i[1] for i in items)
    for a, b in zip(paths, paths[1:]):
        if b == a or b.startswith(a + "/"):
            bad.append("%s: inside another item (%s)" % (b, a))
    for kind, p, keep, nb in items:
        if p == stage_rel or p.startswith(stage_rel + "/") or stage_rel.startswith(p + "/"):
            bad.append("%s: overlaps the staging folder" % p)
        st, kst = None, None
        try:
            st = os.lstat(A(p)); kst = os.lstat(A(keep))
        except OSError as e:
            bad.append("%s: missing (%s)" % (p if st is None else keep, e.strerror)); continue
        if st.st_dev != dev:
            bad.append("%s: not on the same disk" % p)
        if os.path.lexists(os.path.join(stage_dir, p)):
            bad.append("%s: already in the staging folder" % p)
        if kind == "folder":
            if not stat.S_ISDIR(st.st_mode) or not stat.S_ISDIR(kst.st_mode):
                bad.append("%s: not a folder (or its kept copy is not)" % p)
        else:
            if not stat.S_ISREG(st.st_mode) or not stat.S_ISREG(kst.st_mode):
                bad.append("%s: not a plain file (or its kept copy is not)" % p)
            for q, s in ((p, st), (keep, kst)):
                if rec.get(q) != (s.st_size, int(s.st_mtime)):
                    bad.append("%s: changed since the comparison (size %d mtime %d, compared %s)" % (
                        q, s.st_size, int(s.st_mtime), rec.get(q)))
    print("items: %d folders, %d files, %.2f GB; problems: %d" % (
        len(folders), len(files), sum(i[3] for i in items) / 1e9, len(bad)))
    if bad:
        print("\n".join(bad[:50])); sys.exit(1)
    if dry:
        print("dry run: nothing moved (add --apply to move)"); sys.exit(0)
    os.makedirs(stage_dir, exist_ok=True)
    moved = []
    with open(log_p, "a", encoding="utf-8", errors="surrogateescape") as lf:
        for kind, p, keep, nb in items:
            dst = os.path.join(stage_dir, p)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.rename(A(p), dst)
            log_line(lf, kind, p, os.path.relpath(dst, root), keep, nb)
            moved.append((kind, p, keep, nb))
            c = companion(p)
            if c and os.path.lexists(A(c)) and stat.S_ISREG(os.lstat(A(c)).st_mode) \
                    and not os.path.lexists(os.path.join(stage_dir, c)):
                cs = os.lstat(A(c)).st_size
                os.rename(A(c), os.path.join(stage_dir, c))
                log_line(lf, "companion", c, os.path.relpath(os.path.join(stage_dir, c), root), "", cs)
    # notes for the user
    tot = sum(m[3] for m in moved)
    with open(os.path.join(stage_dir, "清单.csv"), "w", encoding="utf-8-sig", newline="") as fo:
        w = csv.writer(fo)
        w.writerow(["序号", "整个文件夹/单个文件", "原来的位置", "现在在这个文件夹里的位置", "一模一样的一份（留在原处）", "大小(GB)"])
        for n, (kind, p, keep, nb) in enumerate(moved, 1):
            w.writerow([n, "整个文件夹" if kind == "folder" else "单个文件", p, p, keep, "%.2f" % (nb / 1e9)])
    nf = sum(1 for m in moved if m[0] == "folder")
    txt = [
        "这个文件夹里放的，全都是“多出来的副本”。",
        "",
        "每一样在 Rescue 上都另有一份一模一样的（从头到尾完整比对过），留在原来的地方没有动。",
        "%s 按你的话从原来的位置挪到了这里，文件夹的层次保持原样：" % time.strftime("%Y-%m-%d %H:%M"),
        "比如这里的 Downloads/某个文件夹，原来就在好盘上的 Downloads/某个文件夹。",
        "一共 %d 个整个的文件夹、%d 个单个文件，%.2f GB。" % (nf, len(moved) - nf, tot / 1e9),
        "每一样原来在哪里、留下的那一份在哪里，见同一个文件夹里的“清单.csv”。",
        "",
        "怎么删：",
        "1. 在 Finder 里把这个文件夹整个拖到废纸篓。",
        "2. 等 Expansion 抹掉以后（或者先把 Expansion 推出）再清倒废纸篓，空间才会真正腾出来。",
        "   Expansion 还接着的时候清倒，会连它的废纸篓一起清掉。",
        "",
        "想留下其中某一些：直接把它拖回原来的位置；或者告诉我，我按记录把全部或其中一部分挪回去。",
        "如果用剪辑软件剪过这里的某个素材，工程里可能显示“素材离线”，重新链接到留下的那一份就好。",
    ]
    with open(os.path.join(stage_dir, "说明.txt"), "w", encoding="utf-8") as fo:
        fo.write("\n".join(txt) + "\n")
    print("moved %d items, %.2f GB, into %s" % (len(moved), tot / 1e9, stage_dir))

elif mode == "undo":
    log_p = args[1]
    rows = [l.rstrip("\n").split("\t") for l in open(log_p, encoding="utf-8", errors="surrogateescape")]
    back = skipped = 0
    for t, kind, orig, staged, keep, nb in reversed(rows):
        if not os.path.lexists(A(staged)) or os.path.lexists(A(orig)):
            skipped += 1; print("skip:", orig); continue
        if not dry:
            os.makedirs(os.path.dirname(A(orig)), exist_ok=True)
            os.rename(A(staged), A(orig))
        back += 1
    print("moved back %d, skipped %d%s" % (back, skipped, " (dry run: add --apply to move back)" if dry else ""))
