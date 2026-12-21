#!/usr/bin/python3
"""
place_finished_r3d.py - put the RED segments finished by r3d_finish.py into their clip folders in the MIRROR, in place
of the cut file (or 0-byte placeholder) they were made from.  Never touches the source volume.  Nothing is deleted:
the old file is moved to BACKUP_ROOT/<path>.

  place_finished_r3d.py FINISH_LOG.jsonl VERIFY_LOG.jsonl VIEW_ROOT MIRROR_ROOT BACKUP_ROOT LOG_DIR [--apply]

FINISH_LOG: the --apply log of r3d_finish.py (rel, src, kept_end, kept_prefix_sha256, out, out_bytes per segment).
VERIFY_LOG: r3d_verify.py run on VIEW_ROOT, where every clip is seen with its finished segments (links).
A move is done only if:
  - the finished file exists at the size r3d_finish.py wrote;
  - the whole clip in VIEW_ROOT was COMPLETE in VERIFY_LOG, and its entry for this segment has that size and is ok;
  - the file in the mirror is still what the segment was made from: either the cut file itself (src) whose first
    kept_end bytes have the logged sha256, or a 0-byte placeholder (the segment was made from a piece found in free
    space);
  - the finished file's first kept_end bytes have that same sha256 (the surviving picture and sound are unchanged).
Without --apply only LOG_DIR/place_finished_plan.tsv is written.  With --apply every move is appended to
LOG_DIR/merge_log.tsv as REPLACE_FINISHED (time, action, path, new bytes, old bytes, backup path).
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, time, hashlib, argparse

ap = argparse.ArgumentParser()
ap.add_argument("finish_log"); ap.add_argument("verify_log"); ap.add_argument("view"); ap.add_argument("mirror")
ap.add_argument("backup"); ap.add_argument("logdir")
ap.add_argument("--apply", action="store_true")
A = ap.parse_args()
MIR = os.path.realpath(A.mirror); BAK = os.path.realpath(A.backup); VIEW = os.path.realpath(A.view)
for p in (MIR, BAK, os.path.realpath(A.logdir)):
    if RP.on_source(p):
        sys.exit("refusing: %s is on the source volume" % p)


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def free_name(path):
    if not os.path.lexists(path):
        return path
    k = 2
    while os.path.lexists("%s.%d" % (path, k)):
        k += 1
    return "%s.%d" % (path, k)


def sha_prefix(path, n):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        left = n
        while left > 0:
            d = f.read(min(16 << 20, left))
            if not d:
                return None
            h.update(d); left -= len(d)
    return h.hexdigest()


verdict = {}
for line in open(A.verify_log, encoding="utf-8"):
    r = json.loads(line)
    verdict[os.path.realpath(r["clip"]) if os.path.exists(r["clip"]) else r["clip"]] = r
    verdict[r["clip"]] = r

jobs = [json.loads(l) for l in open(A.finish_log, encoding="utf-8") if l.strip()]
os.makedirs(A.logdir, exist_ok=True)
plan = open(os.path.join(A.logdir, "place_finished_plan.tsv"), "w", encoding="utf-8")
plan.write("action\tstatus\tnew_bytes\told_bytes\tpath\tnote\n")
logf = open(os.path.join(A.logdir, "merge_log.tsv"), "a", encoding="utf-8") if A.apply else None
for J in jobs:
    rel = J["rel"]; out = J.get("out"); m = os.path.join(MIR, rel)
    cd = os.path.dirname(rel)
    vclip = os.path.join(VIEW, cd.replace("/", "__"), os.path.basename(cd))
    why = ""; old = ""
    if os.path.commonpath([MIR, os.path.abspath(m)]) != MIR:
        why = "path outside the mirror"
    elif not out or not os.path.isfile(out) or os.path.islink(out) or os.path.getsize(out) != J.get("out_bytes"):
        why = "finished file missing or not at its written size"
    elif not os.path.isfile(m) or os.path.islink(m):
        why = "no regular file in the mirror"
    if not why:
        old = os.path.getsize(m)
        V = verdict.get(vclip)
        seg = [s for s in (V or {}).get("segments", []) if s.get("file") == os.path.basename(rel)]
        if V is None:
            why = "clip not verified yet"
        elif V.get("verdict") != "COMPLETE":
            why = "clip verdict %s" % V.get("verdict")
        elif not seg or seg[0].get("size") != J["out_bytes"] or not seg[0].get("ok"):
            why = "the verified clip did not see this finished segment"
    if not why:
        n = J["kept_end"]; want = J["kept_prefix_sha256"]
        if old == 0:
            if os.path.realpath(J["src"]) == os.path.realpath(m):
                why = "made from the mirror file, which is now empty"
        elif os.path.realpath(J["src"]) != os.path.realpath(m):
            why = "made from another file, but the mirror file is not empty"
        elif old < n or sha_prefix(m, n) != want:
            why = "the mirror file changed since the segment was made"
        if not why and sha_prefix(out, n) != want:
            why = "the finished file does not start with the kept bytes"
    status = "REFUSED" if why else "PLANNED"
    if not why and A.apply:
        bk = free_name(os.path.join(BAK, rel))
        try:
            os.makedirs(os.path.dirname(bk), exist_ok=True)
            os.rename(m, bk)
            try:
                os.rename(out, m)
            except OSError:
                os.rename(bk, m)
                raise
            status = "DONE"
            logf.write("%s\tREPLACE_FINISHED\t%s\t%s\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), esc(rel),
                                                                  J["out_bytes"], old, esc(os.path.relpath(bk, BAK))))
            logf.flush()
        except OSError as e:
            status = "FAILED"; why = str(e)
    plan.write("REPLACE_FINISHED\t%s\t%s\t%s\t%s\t%s\n" % (status, J.get("out_bytes", ""), old, esc(rel), esc(why)))
    print(status, J.get("out_bytes", ""), old, rel, why, flush=True)
plan.close()
