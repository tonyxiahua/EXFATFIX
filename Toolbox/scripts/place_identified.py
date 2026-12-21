#!/usr/bin/python3
"""
place_identified.py - put free-space files whose original name was worked out later (evidence per file) into their
own folder in the mirror, in place of the 0-byte placeholder there.  Never touches the source volume; deletes nothing:
the placeholder goes to BACKUP_ROOT/<path>.

  place_identified.py PLAN.tsv [--apply]

PLAN.tsv (tab separated, with header): src (relative to $RESCUE_RECOVERED), dst (relative to
$RESCUE_DEST), evidence (Chinese text for the user).
A move is done only if the source file exists and is not empty, and the mirror file is a 0-byte placeholder (or
absent with an existing folder).  The new file gets the placeholder's access/modify times (the original times).
Each move is logged: logs/merge/merge_log.tsv (REPLACE_EMPTY or NEW), logs/unnamed_restore/unnamed_moves.tsv
(with sha256 and the evidence), logs/merge/README_moves.txt.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, csv, time, hashlib

RR = RP.RECOVERED; MIR = RP.DEST; W = RP.WORK
BAK = W + "/replaced_originals"
plan_path = sys.argv[1]; apply = "--apply" in sys.argv[2:]
rows = list(csv.DictReader(open(plan_path, encoding="utf-8"), delimiter="\t"))
seen = set()
for r in rows:
    src = os.path.join(RR, r["src"]); dst = os.path.join(MIR, r["dst"]); bak = os.path.join(BAK, r["dst"])
    why = ""
    if r["dst"] in seen:
        why = "destination twice in the plan"
    elif not os.path.isfile(src) or os.path.islink(src) or os.path.getsize(src) == 0:
        why = "source missing or empty"
    elif os.path.lexists(dst) and (not os.path.isfile(dst) or os.path.islink(dst) or os.path.getsize(dst) != 0):
        why = "mirror file is not a 0-byte placeholder"
    elif not os.path.lexists(dst) and not os.path.isdir(os.path.dirname(dst)):
        why = "folder missing in the mirror"
    elif os.path.lexists(bak):
        why = "backup path taken"
    seen.add(r["dst"])
    if why or not apply:
        print("REFUSED" if why else "PLANNED", r["dst"], os.path.getsize(src) if os.path.isfile(src) else "", why)
        continue
    h = hashlib.sha256()
    with open(src, "rb") as f:
        for b in iter(lambda: f.read(16 << 20), b""):
            h.update(b)
    sz = os.path.getsize(src)
    had = os.path.lexists(dst)
    st = os.stat(dst) if had else None
    if had:
        os.makedirs(os.path.dirname(bak), exist_ok=True)
        os.rename(dst, bak)
    try:
        os.rename(src, dst)
    except OSError:
        if had:
            os.rename(bak, dst)
        raise
    if st is not None:
        os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns))
    t = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(W + "/logs/merge/merge_log.tsv", "a", encoding="utf-8") as f:
        f.write("%s\t%s\t%s\t%d\t%s\t%s\n" % (t, "REPLACE_EMPTY" if had else "NEW", r["dst"], sz, "0" if had else "",
                                              r["dst"] if had else ""))
    with open(W + "/logs/unnamed_restore/unnamed_moves.tsv", "a", encoding="utf-8") as f:
        f.write("%s\t%s\trestored/%s\t%d\t%s\tidentified 12-07\t%s\n" % (t, r["src"], r["dst"], sz, h.hexdigest(), r["evidence"]))
    with open(W + "/logs/merge/README_moves.txt", "a", encoding="utf-8") as f:
        f.write("%s\t%s -> %s%s: unnamed free-space file identified 12-07 (plan %s): %s\n"
                % (t, r["src"], r["dst"], " (0-byte placeholder -> replaced_originals)" if had else "",
                   os.path.basename(plan_path), r["evidence"]))
    print("DONE", r["dst"], sz)
