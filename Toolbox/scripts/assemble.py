#!/usr/bin/python3
"""
assemble.py - put recovered files under their original names, following a plan.  Used for files whose content was
found in the free space (deleted 0-byte files, cut-off files whose rest lies in a separate piece).

  assemble.py PLAN.tsv OUT_ROOT LOG.tsv [--apply]

PLAN.tsv columns (tab separated, header line first):
  dest        path relative to OUT_ROOT (the original path on the source volume)
  action      MOVE   the single part is a whole recovered file: it is renamed to dest (no copy, no extra space)
              BUILD  the parts are copied one after the other into a new file dest
  parts       ';'-separated:  /abs/path            the whole file
                              /abs/path@OFFSET+LEN  LEN bytes from OFFSET
                              ZERO+LEN             LEN zero bytes (trailing zeros that were trimmed when the piece was saved)
  size        the size dest must have (checked before anything is written)
  mtime ctime times to give dest (Unix seconds; 0 = leave)
  evidence    why the parts are this file (kept in the log)

Rules: nothing is ever written to the source volume; MOVE only takes files from the recovery area (never from the
mirror); a dest that already exists is left alone; BUILD writes DEST.partial and renames it when complete.
Without --apply only checks are made and the result of each line is printed.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, time, hashlib

PLAN, OUT, LOG = sys.argv[1:4]
APPLY = "--apply" in sys.argv[4:]
RECOVERY = RP.RECOVERED
OUT = os.path.realpath(OUT)
if RP.on_source(OUT):
    sys.exit("refusing: OUT_ROOT is on the source volume")


def parse_parts(s):
    out = []
    for p in s.split(";"):
        if p.startswith("ZERO+"):
            out.append((None, 0, int(p[5:])))
        elif "@" in p:
            path, rng = p.rsplit("@", 1); off, ln = rng.split("+")
            out.append((path, int(off), int(ln)))
        else:
            out.append((p, 0, None))
    return out


def set_times(dst, mtime, ctime):
    if ctime and 0 < ctime < time.time():
        os.utime(dst, (ctime, ctime))          # on macOS the creation date follows an earlier modification date
    if mtime and mtime > 0:
        os.utime(dst, (mtime, mtime))


new_log = not os.path.exists(LOG)
log = open(LOG, "a", encoding="utf-8") if APPLY else None
if log and new_log:
    log.write("time\taction\tdest\tsize\tsha256\tparts\tevidence\n")
ok = bad = 0
with open(PLAN, encoding="utf-8") as f:
    head = f.readline().rstrip("\n").split("\t")
    for line in f:
        if not line.strip() or line.startswith("#"):
            continue
        d = dict(zip(head, line.rstrip("\n").split("\t")))
        dest = os.path.realpath(os.path.join(OUT, d["dest"]))
        parts = parse_parts(d["parts"]); size = int(d["size"])
        why = ""
        if os.path.commonpath([OUT, dest]) != OUT:
            why = "dest escapes OUT_ROOT"
        elif os.path.lexists(dest):
            why = "dest exists already (left alone)"
        else:
            total = 0
            for path, off, ln in parts:
                if path is None:
                    total += ln; continue
                rp = os.path.realpath(path)
                if not os.path.isfile(rp):
                    why = "part missing: " + path; break
                fs = os.path.getsize(rp)
                if ln is None:
                    ln = fs - off
                if off + ln > fs:
                    why = "part shorter than planned: " + path; break
                total += ln
            if not why and total != size:
                why = "parts add up to %d, planned size %d" % (total, size)
            if not why and d["action"] == "MOVE":
                rp = os.path.realpath(parts[0][0])
                if len(parts) != 1 or parts[0][1] != 0 or parts[0][2] not in (None, os.path.getsize(rp)):
                    why = "MOVE needs exactly one whole file"
                elif not rp.startswith(RECOVERY + "/"):
                    why = "MOVE only takes files from the recovery area"
                elif os.stat(rp).st_dev != os.stat(OUT).st_dev:
                    why = "MOVE across volumes would copy"
        if why:
            bad += 1; print("SKIP\t%s\t%s" % (d["dest"], why)); continue
        if not APPLY:
            ok += 1; print("PLAN\t%s\t%s\t%d bytes" % (d["action"], d["dest"], size)); continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        sha = ""
        if d["action"] == "MOVE":
            os.rename(os.path.realpath(parts[0][0]), dest)
        else:
            h = hashlib.sha256()
            with open(dest + ".partial", "wb") as o:
                for path, off, ln in parts:
                    if path is None:
                        z = bytes(ln); o.write(z); h.update(z); continue
                    with open(path, "rb") as src:
                        src.seek(off); left = ln if ln is not None else os.path.getsize(path) - off
                        while left > 0:
                            b = src.read(min(16 << 20, left))
                            if not b:
                                raise IOError("short read: " + path)
                            o.write(b); h.update(b); left -= len(b)
                o.flush(); os.fsync(o.fileno())
            if os.path.getsize(dest + ".partial") != size:
                raise IOError("written size differs: " + dest)
            os.rename(dest + ".partial", dest); sha = h.hexdigest()
        set_times(dest, int(d.get("mtime") or 0), int(d.get("ctime") or 0))
        log.write("%s\t%s\t%s\t%d\t%s\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), d["action"], d["dest"], size, sha,
                                                    d["parts"], d.get("evidence", ""))); log.flush()
        ok += 1; print("DONE\t%s\t%s\t%d bytes %s" % (d["action"], d["dest"], size, sha[:16]))
print("ok %d, skipped %d%s" % (ok, bad, "" if APPLY else "  (plan only; add --apply to do it)"))
