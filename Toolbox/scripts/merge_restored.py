#!/usr/bin/python3
"""
merge_restored.py - put restored files back into their original folders in the MIRROR (the copy on the rescue disk).
Never touches the source volume.  Nothing is deleted: what a restored file replaces is moved to a backup folder.

  merge_restored.py RESTORED_ROOT MIRROR_ROOT BACKUP_ROOT LOG_DIR [--apply] [--only RELATIVE/SUBFOLDER]
                    [--exclude RELATIVE/PATH ...] [--skip-list FILE] [--allow-list FILE]
  (excluded / skipped files and folders stay in RESTORED_ROOT and show as EXCLUDED in the plan; with --allow-list,
   files not in that snapshot at the same size stay too and show as NOT_LISTED)

For every file RESTORED_ROOT/<path> the place MIRROR_ROOT/<path> is looked at:
  NEW             nothing there                                     -> the restored file is moved there
  REPLACE_EMPTY   a 0-byte placeholder                              -> placeholder to the backup, restored file in its place
  REPLACE_CUT     a shorter file (whole clusters) whose bytes are exactly the beginning of the restored file
                                                                    -> cut file to the backup, restored file in its place
  SAME            the same content is already there                 -> nothing to do
  CONFLICT        anything else (different content, longer file...) -> nothing is done, listed for a decision
Without --apply only LOG_DIR/merge_plan.tsv is written.  With --apply every move is appended to LOG_DIR/merge_log.tsv.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, time, hashlib, argparse, collections

ap = argparse.ArgumentParser()
ap.add_argument("restored"); ap.add_argument("mirror"); ap.add_argument("backup"); ap.add_argument("logdir")
ap.add_argument("--apply", action="store_true")
ap.add_argument("--only", default="")
ap.add_argument("--exclude", action="append", default=[],
                help="a RELATIVE/PATH (file or folder) under RESTORED_ROOT that is left where it is (may be repeated)")
ap.add_argument("--skip-list", default="",
                help="a file of RELATIVE/PATHs (one per line) under RESTORED_ROOT that are left where they are for now")
ap.add_argument("--allow-list", default="",
                help="a file of RELATIVE/PATH<TAB>SIZE lines (a snapshot of RESTORED_ROOT): only these files, at exactly "
                     "this size, are looked at; any other file (e.g. one a running tool finished after the snapshot, so "
                     "not checked yet) stays where it is")
ap.add_argument("--cluster-size", type=int, default=262144)
ap.add_argument("--forbid", action="append", default=RP.forbidden_roots(),
                help="a place that must never be written to (default: the source volume)")
A = ap.parse_args()
CS = A.cluster_size
RES = os.path.realpath(A.restored); MIR = os.path.realpath(A.mirror); BAK = os.path.realpath(A.backup)
for bad in A.forbid:
    b = os.path.realpath(bad)
    for p in (MIR, BAK, RES, os.path.realpath(A.logdir)):
        if p == b or p.startswith(b + os.sep):
            sys.exit(f"refusing: {p} is on the source volume ({b})")
if not os.path.isdir(RES) or not os.path.isdir(MIR):
    sys.exit("restored root or mirror root does not exist")
if os.stat(RES).st_dev != os.stat(MIR).st_dev:
    sys.exit("refusing: restored files and mirror are on different volumes (a move would become a copy)")
os.makedirs(A.logdir, exist_ok=True)


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def same_prefix(a, b, n):
    """are the first n bytes of the two files identical?"""
    with open(a, "rb") as fa, open(b, "rb") as fb:
        left = n
        while left > 0:
            x = fa.read(min(8 << 20, left)); y = fb.read(len(x))
            if not x or x != y:
                return False
            left -= len(x)
    return True


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(8 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def free_name(path):
    if not os.path.lexists(path):
        return path
    k = 2
    while os.path.lexists(f"{path}.{k}"):
        k += 1
    return f"{path}.{k}"


plan = open(os.path.join(A.logdir, "merge_plan.tsv"), "w", encoding="utf-8", errors="surrogateescape")
plan.write("action\tstatus\trestored_bytes\tmirror_bytes\tpath\tnote\n")
logp = os.path.join(A.logdir, "merge_log.tsv")
logf = None
if A.apply:
    logf = open(logp, "a", encoding="utf-8", errors="surrogateescape")
    if logf.tell() == 0:
        logf.write("time\taction\tpath\tnew_bytes\told_bytes\tbackup\n")
ST = collections.Counter()
EXCL = [os.path.normpath(e).strip(os.sep) for e in A.exclude]
for e in EXCL:
    if not os.path.lexists(os.path.join(RES, e)):
        sys.exit(f"--exclude {e}: no such file or folder under {RES}")


SKIP = set()
if A.skip_list:
    SKIP = {os.path.normpath(l.rstrip("\n")).strip(os.sep)
            for l in open(A.skip_list, encoding="utf-8", errors="surrogateescape") if l.strip()}


ALLOW = None
if A.allow_list:
    ALLOW = {}
    for l in open(A.allow_list, encoding="utf-8", errors="surrogateescape"):
        l = l.rstrip("\n")
        if l:
            r_, s_ = l.rsplit("\t", 1)
            ALLOW[os.path.normpath(r_).strip(os.sep)] = int(s_)


def excluded(rel):
    return rel in SKIP or any(rel == e or rel.startswith(e + os.sep) for e in EXCL)


start = os.path.join(RES, A.only) if A.only else RES
for dp, dn, fn in os.walk(start):
    dn.sort()
    for d in [d for d in dn if excluded(os.path.relpath(os.path.join(dp, d), RES))]:
        dn.remove(d); ST["EXCLUDED folders"] += 1
        plan.write(f"EXCLUDED\tNOTHING_DONE\t\t\t{esc(os.path.relpath(os.path.join(dp, d), RES))}\tleft where it is (--exclude)\n")
    for name in sorted(fn):
        src = os.path.join(dp, name)
        if os.path.islink(src) or not os.path.isfile(src) or name.endswith(".partial") or name == ".DS_Store":
            continue
        rel = os.path.relpath(src, RES)
        if excluded(rel):
            ST["EXCLUDED files"] += 1
            plan.write(f"EXCLUDED\tNOTHING_DONE\t{os.path.getsize(src)}\t\t{esc(rel)}\tleft where it is (--exclude)\n")
            continue
        if ALLOW is not None and ALLOW.get(rel) != os.path.getsize(src):
            ST["NOT_LISTED files"] += 1
            plan.write(f"NOT_LISTED\tNOTHING_DONE\t{os.path.getsize(src)}\t\t{esc(rel)}\t"
                       f"not in the allow list at this size: left where it is\n")
            continue
        dst = os.path.join(MIR, rel)
        if os.path.commonpath([MIR, os.path.abspath(dst)]) != MIR:
            continue
        rs = os.path.getsize(src); ms = ""; note = ""
        if not os.path.lexists(dst):
            action = "NEW"
        elif os.path.islink(dst) or not os.path.isfile(dst):
            action = "CONFLICT"; note = "not a regular file in the mirror"
        else:
            ms = os.path.getsize(dst)
            if ms == 0 and rs > 0:
                action = "REPLACE_EMPTY"
            elif ms == rs:
                action = "SAME" if same_prefix(src, dst, rs) else "CONFLICT"
                note = "" if action == "SAME" else "same size, different content"
            elif 0 < ms < rs and ms % CS == 0:
                if same_prefix(src, dst, ms):
                    action = "REPLACE_CUT"
                else:
                    action = "CONFLICT"; note = "the file in the mirror is not the beginning of the restored file"
            else:
                action = "CONFLICT"; note = "the file in the mirror is longer, or not cut on a cluster boundary"
        status = "PLANNED"
        if A.apply and action in ("NEW", "REPLACE_EMPTY", "REPLACE_CUT"):
            bk = ""
            try:
                if action != "NEW":
                    bk = free_name(os.path.join(BAK, rel))
                    os.makedirs(os.path.dirname(bk), exist_ok=True)
                    os.rename(dst, bk)
                else:
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                try:
                    os.rename(src, dst)
                except OSError:
                    if bk:
                        os.rename(bk, dst)                  # put the old file back: nothing may be lost half-way
                    raise
                status = "DONE"
                logf.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{action}\t{esc(rel)}\t{rs}\t{ms}\t{esc(os.path.relpath(bk, BAK)) if bk else ''}\n")
                logf.flush()
            except OSError as e:
                status = "FAILED"; note = str(e)
        elif action in ("SAME", "CONFLICT"):
            status = "NOTHING_DONE"
        ST[f"{action} {status}"] += 1; ST[f"{action} bytes"] += rs
        plan.write(f"{action}\t{status}\t{rs}\t{ms}\t{esc(rel)}\t{esc(note)}\n")
plan.close()
for k in sorted(ST):
    print(f"{k:28s} {ST[k]:>16,}")
