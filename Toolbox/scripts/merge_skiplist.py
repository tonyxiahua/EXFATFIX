#!/usr/bin/python3
"""
merge_skiplist.py - list the videos under RESTORED_ROOT that are NOT yet frame-checked OK, so that merge_restored.py
leaves them where they are for now (--skip-list).  Read-only; writes only OUT.

  merge_skiplist.py RESTORED_ROOT SAMPLE_CHECK.jsonl OUT.txt [--accept RELATIVE/PATH ...]

A video (.mp4 / .mov) may be merged when its newest frame-check record (same path, same size) says OK, or when it is
named with --accept (a file whose known damage is documented, e.g. one clip the owner has looked at and accepted).  Every other video is listed.
Files that are not videos are not listed (they were checked by the tool that restored them).
"""
import os, sys, json, argparse

ap = argparse.ArgumentParser()
ap.add_argument("restored"); ap.add_argument("checks"); ap.add_argument("out")
ap.add_argument("--accept", action="append", default=[])
ap.add_argument("--r3dne-checks", default="",
                help="r3dne_verify.py output: Nikon RED files (.R3D that start with 'ftyp') may be merged only when "
                     "their newest record there (same path, same size) says 'one clip'; every other one is listed")
A = ap.parse_args()
RES = os.path.realpath(A.restored)
latest = {}
for line in open(A.checks, encoding="utf-8", errors="surrogateescape"):
    try:
        d = json.loads(line)
    except ValueError:
        continue
    p = d.get("path") or d.get("file")
    if p:
        latest[os.path.realpath(p)] = d
acc = {os.path.normpath(a).strip(os.sep) for a in A.accept}
skip = []; ok = 0; accepted = 0; why = {}
for dp, dn, fn in os.walk(RES):
    for n in fn:
        if not n.lower().endswith((".mp4", ".mov")) or n.endswith(".partial"):
            continue
        full = os.path.join(dp, n); rel = os.path.relpath(full, RES)
        d = latest.get(os.path.realpath(full))
        if rel in acc:
            accepted += 1
        elif d and d.get("verdict") == "OK" and d.get("size") == os.path.getsize(full):
            ok += 1
        else:
            skip.append(rel)
            k = "not checked yet" if not d else ("size changed" if d.get("size") != os.path.getsize(full)
                                                 else d.get("verdict"))
            why[k] = why.get(k, 0) + 1
if A.r3dne_checks:
    rv = {}
    for line in open(A.r3dne_checks, encoding="utf-8", errors="surrogateescape"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        rv[os.path.realpath(d["path"])] = d
    for dp, dn, fn in os.walk(RES):
        for n in fn:
            if not n.lower().endswith(".r3d") or n.startswith("._"):
                continue
            full = os.path.join(dp, n)
            with open(full, "rb") as fh:
                if fh.read(8)[4:8] != b"ftyp":
                    continue                      # classic RED (RED2) files: checked by r3d_stitch / their records
            d = rv.get(os.path.realpath(full)); rel = os.path.relpath(full, RES)
            same = d is not None and d.get("size") == os.path.getsize(full)    # a record without size: re-check
            if same and d.get("result") == "one clip":
                ok += 1
            else:
                skip.append(rel)
                k = "Nikon RED: " + (d.get("result") if same else "checked another version" if d else "not checked yet")
                why[k] = why.get(k, 0) + 1
with open(A.out, "w", encoding="utf-8", errors="surrogateescape") as f:
    for r in sorted(skip):
        f.write(r + "\n")
print("videos frame-checked OK:", ok, "| accepted with documented damage:", accepted, "| left for later:", len(skip), why)
