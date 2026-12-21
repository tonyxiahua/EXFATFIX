#!/usr/bin/python3
"""
dupes_safe_check.py - independent check of dupes_safe.py's lists: if the user deleted every folder in folders.jsonl
and every file in files.jsonl, would each content still have a copy left?  Read-only.

  dupes_safe_check.py SAFE_OUT_DIR VERIFIED.jsonl

Checks
1. no folder to keep ("keep") lies inside a folder to delete, and no two folders to delete contain each other;
2. every group of identical files (whole-file comparison) keeps at least one copy outside everything to delete;
3. every file to delete has its named "keep" copy outside everything to delete, and that copy is on the disk now
   with the same size;
4. every file to delete is on the disk now with the size the comparison saw.
Prints OK or the list of problems.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json

ROOT = RP.DEST
safe, verified_p = sys.argv[1:3]
folders = [json.loads(l) for l in open(os.path.join(safe, "folders.jsonl"), encoding="utf-8", errors="surrogateescape")]
files = [json.loads(l) for l in open(os.path.join(safe, "files.jsonl"), encoding="utf-8", errors="surrogateescape")]
dels = [r["delete"] for r in folders]
del_files = set(f["delete"] for f in files)


def inside(p, d):
    return p == d or p.startswith(d + "/")


def gone(p):
    return p in del_files or any(inside(p, d) for d in dels)


bad = []
for r in folders:
    if any(inside(r["keep"], d) for d in dels):
        bad.append("kept folder inside a deleted folder: %s (deleting %s)" % (r["keep"], r["delete"]))
    for d in dels:
        if d != r["delete"] and inside(r["delete"], d):
            bad.append("nested deletions: %s inside %s" % (r["delete"], d))
groups = 0; sizes = {}
for l in open(verified_p, encoding="utf-8", errors="surrogateescape"):
    g = json.loads(l)
    for s in g["same"]:
        groups += 1
        for f in s:
            sizes[f["path"]] = f["size"]
        if all(gone(f["path"]) for f in s):
            bad.append("no copy left: %s" % [f["path"] for f in s])
for f in files:
    if gone(f["keep"]):
        bad.append("the copy to keep is itself to be deleted: %s" % f["keep"])
    for p in (f["delete"], f["keep"]):
        try:
            st = os.lstat(os.path.join(ROOT, p))
            if st.st_size != sizes.get(p, f["size"]):
                bad.append("size changed: %s" % p)
        except OSError as e:
            bad.append("not on the disk: %s (%s)" % (p, e.strerror))
for r in folders:
    if not os.path.isdir(os.path.join(ROOT, r["delete"])) or not os.path.isdir(os.path.join(ROOT, r["keep"])):
        bad.append("folder missing: %s or %s" % (r["delete"], r["keep"]))
print("checked %d groups, %d folders, %d files" % (groups, len(folders), len(files)))
print("OK" if not bad else "PROBLEMS %d:\n%s" % (len(bad), "\n".join(bad[:100])))
sys.exit(1 if bad else 0)
