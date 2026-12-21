#!/usr/bin/python3
"""
mirror_index.py - list every file on the Rescue disk (except the work folder and macOS system folders) with
size, modification time, birth time, inode and link count.  Reads directory entries only (no file contents).

  mirror_index.py OUT.tsv
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, time
ROOT = RP.DEST
SKIP = {"_rescue_work", ".Spotlight-V100", ".Trashes", ".fseventsd", ".TemporaryItems", ".DocumentRevisions-V100"}
out = open(sys.argv[1] + ".part", "w", encoding="utf-8", errors="surrogateescape")
out.write("size\tmtime\tbirthtime\tino\tnlink\tpath\n")
n = 0; t0 = time.time(); errs = 0
stack = [ROOT]
while stack:
    d = stack.pop()
    try:
        it = list(os.scandir(d))
    except OSError:
        errs += 1; continue
    for e in it:
        if d == ROOT and e.name in SKIP:
            continue
        try:
            if e.is_dir(follow_symlinks=False):
                stack.append(e.path); continue
            st = e.stat(follow_symlinks=False)
        except OSError:
            errs += 1; continue
        out.write("%d\t%d\t%d\t%d\t%d\t%s\n" % (st.st_size, st.st_mtime, getattr(st, "st_birthtime", 0), st.st_ino, st.st_nlink,
                                            os.path.relpath(e.path, ROOT)))
        n += 1
out.close(); os.rename(sys.argv[1] + ".part", sys.argv[1])
print("files", n, "errors", errs, "seconds", round(time.time() - t0))
