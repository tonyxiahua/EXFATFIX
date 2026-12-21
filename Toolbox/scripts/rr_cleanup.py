#!/usr/bin/python3
"""
rr_cleanup.py - move the leftovers of earlier steps out of $RESCUE_RECOVERED into
$RESCUE_WORK, so that _Recovered_from_FreeSpace keeps only material that is not in the mirror yet.
Moves only (same volume, os.rename); deletes nothing; never overwrites (a taken destination stops that move).

  rr_cleanup.py [--apply]

Each moved file is one row in logs/merge/rr_cleanup_1207.tsv; one summary line per group goes to
logs/merge/README_moves.txt.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, time

RR = RP.RECOVERED; W = RP.WORK; M = RP.DEST
apply = "--apply" in sys.argv[1:]
SUP = W + "/superseded"

# (source under RR, destination under W, why)
GROUPS = [
    ("playable_start", "superseded/playable_start_older",
     "older playable beginnings (12-04/12-05); each file has a larger, better version in the mirror now (merge_log REPLACE_CUT / NEW / REPLACE_PLAYABLE)"),
    ("untrunc_out", "superseded/untrunc_out",
     "untrunc experiments: other tools (atomos_rebuild.py, avc_rebuild.py) were used for these files; these candidates were not used"),
    ("named/$RECYCLE.BIN", "superseded/named_system_leftovers/$RECYCLE.BIN",
     "4 KB unreadable Windows recycle-bin item ($R file, no header) found by name in free space"),
    ("named/.Spotlight-V100", "superseded/named_system_leftovers/.Spotlight-V100",
     "macOS Spotlight index scraps (tmp.movePlan, tmp.spotlight.state)"),
    ("dirs", "raw_directory_dumps",
     "raw copies of 626 old directory clusters read from the free space (used to find lost names); evidence, not user files"),
]
EMPTY = ["_counter_fix_hold", "atomos_rebuilt", "avc_rebuilt", "finished_r3d", "restored", "restored_review",
         "playable_start", "untrunc_out", "named"]
EMPTY_DST = "superseded/empty_dirs_from_RR_1207"


def files_under(p):
    out = []
    for dp, dn, fn in os.walk(p):
        for f in fn:
            out.append(os.path.join(dp, f))
    return out


rows = []; problems = []
t = time.strftime("%Y-%m-%d %H:%M:%S")
for src_rel, dst_rel, why in GROUPS:
    src = os.path.join(RR, src_rel); dst = os.path.join(W, dst_rel)
    if not os.path.lexists(src):
        print("SKIP (gone)", src_rel); continue
    fl = files_under(src)
    if os.path.lexists(dst):
        problems.append("destination exists: " + dst); print("REFUSED", src_rel, "->", dst_rel, "(destination exists)"); continue
    n = len([f for f in fl if os.path.basename(f) != ".DS_Store"]); b = sum(os.path.getsize(f) for f in fl)
    print("%s %s -> %s : %d files, %d bytes" % ("MOVE" if apply else "PLAN", src_rel, dst_rel, n, b))
    if apply:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.rename(src, dst)
        for f in fl:
            rel = os.path.relpath(f, src)
            rows.append((t, "_Recovered_from_FreeSpace/" + os.path.join(src_rel, rel),
                         "_rescue_work/" + os.path.join(dst_rel, rel), str(os.path.getsize(os.path.join(dst, rel))), why))
        with open(W + "/logs/merge/README_moves.txt", "a", encoding="utf-8") as f:
            f.write("%s\t_Recovered_from_FreeSpace/%s -> _rescue_work/%s (%d files, %d bytes; list in rr_cleanup_1207.tsv): %s\n"
                    % (t, src_rel, dst_rel, n, b, why))

# empty folder trees (only folders and .DS_Store left)
for name in EMPTY:
    src = os.path.join(RR, name)
    if not os.path.lexists(src):
        continue
    left = [f for f in files_under(src) if os.path.basename(f) != ".DS_Store"]
    if left:
        print("KEEP (not empty)", name, len(left), left[:3]); continue
    dst = os.path.join(W, EMPTY_DST, name)
    if os.path.lexists(dst):
        problems.append("destination exists: " + dst); print("REFUSED", name); continue
    print("%s empty tree %s -> %s" % ("MOVE" if apply else "PLAN", name, EMPTY_DST + "/" + name))
    if apply:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.rename(src, dst)
        with open(W + "/logs/merge/README_moves.txt", "a", encoding="utf-8") as f:
            f.write("%s\t_Recovered_from_FreeSpace/%s -> _rescue_work/%s/%s: empty folder tree (everything in it was put into the mirror or moved earlier)\n"
                    % (t, name, EMPTY_DST, name))

if apply and rows:
    tsv = W + "/logs/merge/rr_cleanup_1207.tsv"; new = not os.path.exists(tsv)
    with open(tsv, "a", encoding="utf-8") as f:
        if new:
            f.write("time\tfrom\tto\tbytes\twhy\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
print("problems:", problems or "none")
