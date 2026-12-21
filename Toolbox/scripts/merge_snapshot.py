#!/usr/bin/python3
"""
merge_snapshot.py - snapshot of RESTORED_ROOT for merge_restored.py --allow-list: one RELATIVE/PATH<TAB>SIZE line per
regular file (not .partial files, not .DS_Store, not links).  Read-only; writes only OUT.

  merge_snapshot.py RESTORED_ROOT OUT

Take the snapshot BEFORE making the skip list (merge_skiplist.py): then every file in the snapshot was judged by the
skip list, and a file that a running tool finishes later is in neither, so merge_restored.py leaves it where it is.
"""
import os, sys

RES = os.path.realpath(sys.argv[1]); OUT = sys.argv[2]
n = b = 0
with open(OUT + ".tmp", "w", encoding="utf-8", errors="surrogateescape") as f:
    for dp, dn, fn in os.walk(RES):
        dn.sort()
        for name in sorted(fn):
            p = os.path.join(dp, name)
            if os.path.islink(p) or not os.path.isfile(p) or name.endswith(".partial") or name == ".DS_Store":
                continue
            rel = os.path.relpath(p, RES)
            if "\n" in rel or "\t" in rel:
                continue                                      # cannot be written as one line: left out (stays put)
            s = os.path.getsize(p); f.write(f"{rel}\t{s}\n"); n += 1; b += s
os.replace(OUT + ".tmp", OUT)
print("snapshot:", n, "files,", round(b / 1e9, 1), "GB")
