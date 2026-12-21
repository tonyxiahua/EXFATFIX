#!/usr/bin/python3
"""
place_playable.py - put a playable beginning into its own folder in the MIRROR, in place of the cut file it was made
from.  Never touches the source volume.  Nothing is deleted: the cut file is moved to BACKUP_ROOT/<path>.

  place_playable.py PLAYABLE_ROOT MIRROR_ROOT BACKUP_ROOT LOG_DIR RELPATH ... [--apply]

A playable beginning (tail_partial.py / r3dne_complete.py, ISO-BMFF: .R3D NE, .MOV, .MP4) is the cut file's own data,
plus what was found after it, with a new index (moov) for the frames that are there.  A move is done only if:
  - both files start with the same ftyp box and have a moov box and an mdat box, and the mdat data starts at the same
    offset in both (the new index was written into the room of the old one);
  - the playable file is at least as long as the cut file, and every byte of the cut file from the start of the mdat data
    to its end is the same in the playable file (so the playable file holds all the picture and sound the cut file has).
With --cut-without-moov (12-06) the cut file may lack its moov box (it was at the end of the lost part: Atomos Ninja
and Apple-exported movies); the playable file must still have one.
Without --apply only LOG_DIR/place_playable_plan.tsv is written.  With --apply every move is appended to
LOG_DIR/merge_log.tsv as REPLACE_PLAYABLE (time, action, path, new bytes, old bytes, backup path).
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, time, struct, argparse

ap = argparse.ArgumentParser()
ap.add_argument("playable"); ap.add_argument("mirror"); ap.add_argument("backup"); ap.add_argument("logdir")
ap.add_argument("paths", nargs="+")
ap.add_argument("--apply", action="store_true")
ap.add_argument("--allow-shorter", action="store_true",
                help="(12-07) the playable file may be shorter than the cut file when the cut file has no moov (it is "
                     "cut): the playable file's media data must then equal the cut file's bytes at the same place up to "
                     "the end of its mdat box; the cut file's last bytes, which no frame index covers, stay in the backup")
ap.add_argument("--cut-without-moov", action="store_true",
                help="(12-06) the cut file had its index (moov) at its end, which is lost: only the playable file "
                     "needs a moov box; every other check stays")
A = ap.parse_args()
PS = os.path.realpath(A.playable); MIR = os.path.realpath(A.mirror); BAK = os.path.realpath(A.backup)
for p in (PS, MIR, BAK, os.path.realpath(A.logdir)):
    if RP.on_source(p):
        sys.exit("refusing: %s is on the source volume" % p)
if os.stat(PS).st_dev != os.stat(MIR).st_dev:
    sys.exit("refusing: playable files and mirror are on different volumes (a move would become a copy)")


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def boxes(path):
    """top-level boxes: [(type, offset, header length, size)]"""
    out = []; pos = 0; size = os.path.getsize(path)
    with open(path, "rb") as f:
        while pos + 8 <= size and len(out) < 64:
            f.seek(pos); h = f.read(16)
            n = struct.unpack(">I", h[:4])[0]; t = h[4:8]; hl = 8
            if n == 1:
                n = struct.unpack(">Q", h[8:16])[0]; hl = 16
            elif n == 0:
                n = size - pos
            if n < hl:
                break
            out.append((t, pos, hl, n)); pos += n
    return out


def free_name(path):
    if not os.path.lexists(path):
        return path
    k = 2
    while os.path.lexists("%s.%d" % (path, k)):
        k += 1
    return "%s.%d" % (path, k)


def same_from(a, b, start, end):
    with open(a, "rb") as fa, open(b, "rb") as fb:
        fa.seek(start); fb.seek(start); left = end - start
        while left > 0:
            x = fa.read(min(8 << 20, left)); y = fb.read(len(x))
            if not x or x != y:
                return False
            left -= len(x)
    return True


def check(p, m):
    if not os.path.isfile(p) or os.path.islink(p):
        return "no playable file"
    if not os.path.isfile(m) or os.path.islink(m):
        return "no cut file in the mirror"
    sp, sm = os.path.getsize(p), os.path.getsize(m)
    bp, bm = boxes(p), boxes(m)
    tp, tm = {t: (o, hl) for t, o, hl, n in bp}, {t: (o, hl) for t, o, hl, n in bm}
    shorter = sp < sm
    if shorter and not (A.allow_shorter and b"moov" not in tm):
        return "the playable file is shorter than the cut file"
    for need in (b"ftyp", b"moov", b"mdat"):
        if need not in tp or (need not in tm and not (need == b"moov" and A.cut_without_moov)):
            return "no %s box" % need.decode()
    if bp[0][0] != b"ftyp" or bm[0][0] != b"ftyp" or bp[0][3] != bm[0][3] or not same_from(p, m, 0, bp[0][3]):
        return "the ftyp boxes differ"
    dp = tp[b"mdat"][0] + tp[b"mdat"][1]; dm = tm[b"mdat"][0] + tm[b"mdat"][1]
    if dp != dm:
        return "the media data starts at different places"
    if shorter:
        mend = next(o + n for t, o, hl, n in bp if t == b"mdat")
        if mend > sm or not same_from(p, m, dm, mend):
            return "the media data differs"
    elif not same_from(p, m, dm, sm):
        return "the media data differs"
    return ""


os.makedirs(A.logdir, exist_ok=True)
plan = open(os.path.join(A.logdir, "place_playable_plan.tsv"), "w", encoding="utf-8")
plan.write("action\tstatus\tplayable_bytes\tcut_bytes\tpath\tnote\n")
logf = None
if A.apply:
    logf = open(os.path.join(A.logdir, "merge_log.tsv"), "a", encoding="utf-8")
for rel in A.paths:
    rel = os.path.normpath(rel).strip(os.sep)
    p = os.path.join(PS, rel); m = os.path.join(MIR, rel)
    if os.path.commonpath([MIR, os.path.abspath(m)]) != MIR or os.path.commonpath([PS, os.path.abspath(p)]) != PS:
        continue
    why = check(p, m)
    sp = os.path.getsize(p) if os.path.isfile(p) else ""; sm = os.path.getsize(m) if os.path.isfile(m) else ""
    status = "REFUSED" if why else "PLANNED"
    if not why and A.apply:
        bk = free_name(os.path.join(BAK, rel))
        try:
            os.makedirs(os.path.dirname(bk), exist_ok=True)
            os.rename(m, bk)
            try:
                os.rename(p, m)
            except OSError:
                os.rename(bk, m)                      # put the cut file back: nothing may be lost half-way
                raise
            status = "DONE"
            logf.write("%s\tREPLACE_PLAYABLE\t%s\t%s\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), esc(rel), sp, sm,
                                                                  esc(os.path.relpath(bk, BAK))))
            logf.flush()
        except OSError as e:
            status = "FAILED"; why = str(e)
    plan.write("REPLACE_PLAYABLE\t%s\t%s\t%s\t%s\t%s\n" % (status, sp, sm, esc(rel), esc(why)))
    print(status, sp, sm, rel, why, flush=True)
plan.close()
