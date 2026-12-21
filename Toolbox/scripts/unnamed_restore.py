#!/usr/bin/python3
"""
unnamed_restore.py - put recovered files that had no name (carve outputs) back under the name of the 0-byte file
they were proven to be (PLAN.tsv: carved, dest, method, evidence).  Without --apply only checks and prints.
Moves within the rescue disk only (rename); the 0-byte file in the main copy is only read; nothing is deleted.

  unnamed_restore.py PLAN.tsv CARVE_MANIFEST.tsv COPY_MANIFEST.tsv RECOVERED_ROOT MIRROR_ROOT MOVES_LOG.tsv [--apply]

Checks per row: the carved file is there with the size and the checksum the carve manifest gives; the file of that
name in the main copy is 0 bytes long; nothing is at RECOVERED_ROOT/restored/<dest> yet.  The moved file gets the
original file's times (from the copy manifest).
"""
import os, sys, csv, time, hashlib, unicodedata

PLAN, CM, MM, RR, MIR, LOG = sys.argv[1:7]
APPLY = "--apply" in sys.argv[7:]
csv.field_size_limit(1 << 30)
SFM = {0xF001 + i: chr(1 + i) for i in range(31)}
SFM.update({0xF020: '"', 0xF021: "*", 0xF022: ":", 0xF023: "<", 0xF024: ">", 0xF025: "?", 0xF026: "\\",
            0xF027: "|", 0xF028: " ", 0xF029: "."})


def norm(p):
    return unicodedata.normalize("NFC", "/".join(c.translate(SFM).rstrip(" .") for c in p.split("/")))


plan = list(csv.DictReader(open(PLAN, encoding="utf-8"), delimiter="\t"))
carve = {}
for r in csv.DictReader(open(CM, encoding="utf-8", errors="surrogateescape"), delimiter="\t"):
    carve[r["dst"]] = r
want = {norm(r["dest"]) for r in plan}
man = {}
with open(MM, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t"); ix = {k: h.index(k) for k in h}
    for line in f:
        q = line.rstrip("\n").split("\t")
        k = norm(q[ix["relpath"]])
        if k in want:
            man[k] = dict(size=int(q[ix["size"]]), mtime=float(q[ix["mtime"]] or 0),
                          birth=float(q[ix["birthtime"]] or 0), dst=q[ix["dst_relpath"]] or q[ix["relpath"]])
if APPLY and not os.path.exists(LOG):
    with open(LOG, "w", encoding="utf-8") as f:
        f.write("time\tfrom\tto\tbytes\tsha256\tmethod\tevidence\n")
ok = bad = 0
for r in plan:
    src = os.path.join(RR, r["carved"]); m = man.get(norm(r["dest"])); c = carve.get(r["carved"])
    why = None
    if not m:
        why = "no such file in the main copy"
    elif m["size"] != 0:
        why = "the file in the main copy is not 0 bytes (%d)" % m["size"]
    elif not c:
        why = "not in the carve manifest"
    elif not os.path.isfile(src) or os.path.getsize(src) != int(c["bytes"]):
        why = "carved file missing or of another size"
    else:
        mfile = os.path.join(MIR, m["dst"])
        if not os.path.isfile(mfile) or os.path.getsize(mfile) != 0:
            why = "the 0-byte file is not in the mirror as expected"
    dst = os.path.join(RR, "restored", m["dst"]) if m else ""
    if not why and os.path.lexists(dst):
        why = "a file exists there already"
    if not why:
        hs = hashlib.sha256()
        with open(src, "rb") as f:
            for b in iter(lambda: f.read(64 << 20), b""):
                hs.update(b)
        if hs.hexdigest() != c["sha256"]:
            why = "checksum differs from the carve manifest"
    if why:
        bad += 1; print("SKIP", r["carved"], "->", r["dest"], ":", why); continue
    ok += 1
    print(("MOVE " if APPLY else "WOULD MOVE "), r["carved"], "->", "restored/" + m["dst"], "|", r["evidence"])
    if APPLY:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.rename(src, dst)
        try:
            if 0 < m["birth"] < time.time():
                os.utime(dst, (m["birth"], m["birth"]))
            if m["mtime"] > 0:
                os.utime(dst, (m["mtime"], m["mtime"]))
        except OSError:
            pass
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("\t".join([time.strftime("%Y-%m-%d %H:%M:%S"), r["carved"], "restored/" + m["dst"], c["bytes"],
                               c["sha256"], r["method"], r["evidence"]]) + "\n")
print("ok", ok, "skipped", bad, "(applied)" if APPLY else "(dry run)")
