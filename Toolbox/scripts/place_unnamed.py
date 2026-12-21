#!/usr/bin/python3
"""
place_unnamed.py - put found files that have lost their names (rows of 报告/空闲区里没有名字的素材_清单.csv) into a
folder of the MIRROR the user named, each under a name made from its capture time.  Never touches the source volume.
Nothing is deleted or overwritten: a file is moved (same disk) only if nothing is at its new place yet.

  place_unnamed.py LIST.csv MIRROR_ROOT TARGET_SUBFOLDER LOG_DIR --match TEXT --prefix PREFIX [--apply]

Rows whose first column ("可能属于") starts with TEXT are taken.  New name: PREFIX_YYYYMMDD_HHMMSS.<ext> from the
capture time column ("拍摄时间", local time); a second file of the same second gets _2, _3 ...  The file must still be
where the list says (under $RESCUE_RECOVERED) with the size the list gives.  Its modification
time is set to the end of the recording (capture time + duration), as a camera leaves it.
Without --apply only LOG_DIR/place_unnamed_plan.tsv is written; with --apply every move is appended to
LOG_DIR/place_unnamed_log.tsv (time, action NEW_FROM_FOUND, mirror path, bytes, where it was under
_Recovered_from_FreeSpace, modification time set).  merge_log.tsv is left alone: its last column means a backup there.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, csv, time, argparse, datetime

ap = argparse.ArgumentParser()
ap.add_argument("list"); ap.add_argument("mirror"); ap.add_argument("target"); ap.add_argument("logdir")
ap.add_argument("--match", required=True); ap.add_argument("--prefix", required=True)
ap.add_argument("--apply", action="store_true")
A = ap.parse_args()
RR = RP.RECOVERED
MIR = os.path.realpath(A.mirror)
for p in (MIR, os.path.realpath(A.logdir)):
    if RP.on_source(p):
        sys.exit("refusing: %s is on the source volume" % p)
if os.stat(RR).st_dev != os.stat(MIR).st_dev:
    sys.exit("refusing: found files and mirror are on different volumes")
rows = list(csv.reader(open(A.list, encoding="utf-8-sig")))
h = rows[0]
iW, iT, iS, iD, iL = (h.index(x) for x in ("可能属于", "拍摄时间", "大小（字节）", "时长（秒）", "现在放在哪里（_Recovered_from_FreeSpace 下）"))
pick = sorted((r for r in rows[1:] if r[iW].startswith(A.match)), key=lambda r: r[iT])
tdir = os.path.join(MIR, A.target)
if os.path.commonpath([MIR, os.path.abspath(tdir)]) != MIR:
    sys.exit("refusing: the target folder is outside the mirror")
plan = []; used = set()
for r in pick:
    t = datetime.datetime.strptime(r[iT], "%Y-%m-%d %H:%M:%S")
    ext = os.path.splitext(r[iL])[1].upper() or ".MP4"
    base = "%s_%s" % (A.prefix, t.strftime("%Y%m%d_%H%M%S")); name = base + ext; k = 2
    while name in used or os.path.lexists(os.path.join(tdir, name)):
        name = "%s_%d%s" % (base, k, ext); k += 1
    used.add(name)
    src = os.path.join(RR, r[iL]); dst = os.path.join(tdir, name)
    why = ""
    if not os.path.isfile(src) or os.path.islink(src):
        why = "not where the list says"
    elif os.path.getsize(src) != int(r[iS]):
        why = "size differs from the list"
    end = t.timestamp() + float(r[iD] or 0)
    plan.append((src, dst, int(r[iS]), end, why))
os.makedirs(A.logdir, exist_ok=True)
with open(os.path.join(A.logdir, "place_unnamed_plan.tsv"), "w", encoding="utf-8") as f:
    f.write("status\tbytes\tfrom\tto\tmtime\tnote\n")
    logf = None
    if A.apply:
        lp = os.path.join(A.logdir, "place_unnamed_log.tsv"); fresh = not os.path.exists(lp)
        logf = open(lp, "a", encoding="utf-8")
        if fresh:
            logf.write("time\taction\tpath\tbytes\tfrom\tmtime\n")
    for src, dst, size, end, why in plan:
        status = "REFUSED" if why else "PLANNED"
        if not why and A.apply:
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                if os.path.lexists(dst):
                    raise OSError("something is at the new place already")
                os.rename(src, dst)
                status = "DONE"
                try:
                    os.utime(dst, (end, end))
                except OSError as e:
                    why = "moved; modification time not set: %s" % e
                logf.write("%s\tNEW_FROM_FOUND\t%s\t%d\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"),
                           os.path.relpath(dst, MIR), size, os.path.relpath(src, RR),
                           time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(end))))
                logf.flush()
            except OSError as e:
                status = "FAILED"; why = str(e)
        f.write("%s\t%d\t%s\t%s\t%s\t%s\n" % (status, size, os.path.relpath(src, RR), os.path.relpath(dst, MIR),
                                             time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(end)), why))
        print(status, size, os.path.relpath(src, RR), "->", os.path.relpath(dst, MIR), why, flush=True)
