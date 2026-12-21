#!/usr/bin/python3
"""
use_copies.py - for damaged files (0 bytes or cut) that have a complete copy in another folder of the mirror, put a
COPY of that complete file into RESTORED_ROOT/<damaged path>, so the merge can put it in place like any restored file.
The complete copy itself is only read.  Nothing is written to the source volume.

  use_copies.py COPIES_ELSEWHERE.tsv COPY_MANIFEST MIRROR_ROOT RESTORED_ROOT LOG.tsv [--apply]

Rows of COPIES_ELSEWHERE.tsv with copy_complete=yes are used.  Skipped when a restored file already exists for the
damaged path (then its checksum is compared with the copy's and reported).  The copy is checked: its SHA-256 while
copying must equal the checksum the main copy recorded for the complete file; for a cut file, the cut part in the
mirror must be exactly the beginning of the copy.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, csv, hashlib, time, shutil, unicodedata

COPIES, MAN, MIR, RES, LOG = sys.argv[1:6]
APPLY = "--apply" in sys.argv
for p in (MIR, RES, LOG):
    if RP.on_source(p):
        sys.exit("refusing: %s is on the source volume" % p)
csv.field_size_limit(1 << 30)
SFM = {0xF001 + i: chr(1 + i) for i in range(31)}
SFM.update({0xF020: '"', 0xF021: "*", 0xF022: ":", 0xF023: "<", 0xF024: ">", 0xF025: "?", 0xF026: "\\",
            0xF027: "|", 0xF028: " ", 0xF029: "."})


def norm(p):
    return unicodedata.normalize("NFC", "/".join(c.translate(SFM).rstrip(" .") for c in p.split("/")))


rows = [r for r in csv.DictReader(open(COPIES, encoding="utf-8", errors="surrogateescape"), delimiter="\t")
        if r["copy_complete"] == "yes"]
want = {}
for r in rows:
    want[norm(r["damaged"])] = None; want[norm(r["copy"])] = None
info = {}
with open(MAN, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t")
    ix = {k: i for i, k in enumerate(h)}
    for line in f:
        p = line.rstrip("\n").split("\t")
        k = norm(p[ix["relpath"]])
        if k in want:
            info[k] = dict(size=int(p[ix["size"]]), mtime=int(p[ix["mtime"]]), btime=int(p[ix["birthtime"]]),
                           sha=p[ix["sha256"]], dst=p[ix["dst_relpath"]] or p[ix["relpath"]])


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(32 << 20)
            if not b:
                return h.hexdigest()
            h.update(b)


out = open(LOG, "a", encoding="utf-8", errors="surrogateescape")
if out.tell() == 0:
    out.write("time\tstatus\tdamaged\tcopy\tbytes\tsha256\tnote\n")
for r in rows:
    d = info.get(norm(r["damaged"])); c = info.get(norm(r["copy"]))
    if not d or not c:
        print("NOT IN MANIFEST", r["damaged"]); continue
    dest = os.path.join(RES, d["dst"]); srcf = os.path.join(MIR, c["dst"])
    status = note = ""; sha = ""
    if os.path.lexists(dest):
        s = sha_file(dest)
        status = "ALREADY_RESTORED"; note = "identical to the copy" if s == c["sha"] else "DIFFERS from the copy"
        sha = s
    elif not os.path.isfile(srcf) or os.path.getsize(srcf) != c["size"]:
        status = "COPY_MISSING"
    else:
        dm = os.path.join(MIR, d["dst"])
        if r["kind"] == "cut" and os.path.isfile(dm):
            n = os.path.getsize(dm)
            with open(dm, "rb") as a, open(srcf, "rb") as b:
                same = True; left = n
                while left > 0 and same:
                    x = a.read(min(32 << 20, left)); y = b.read(len(x))
                    same = x == y and bool(x); left -= len(x)
            if not same:
                status = "CUT_PART_DIFFERS"
        if not status:
            status = "PLANNED"
            if APPLY:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                tmp = dest + ".partial"; h = hashlib.sha256()
                with open(srcf, "rb") as a, open(tmp, "wb") as b:
                    while True:
                        x = a.read(32 << 20)
                        if not x:
                            break
                        b.write(x); h.update(x)
                    b.flush(); os.fsync(b.fileno())
                sha = h.hexdigest()
                if sha != c["sha"]:
                    status = "CHECKSUM_DIFFERS"; note = "left as .partial"
                else:
                    os.rename(tmp, dest)
                    os.utime(dest, (d["btime"] or c["btime"],) * 2)
                    os.utime(dest, (d["mtime"] or c["mtime"],) * 2)
                    status = "COPIED"
    out.write("%s\t%s\t%s\t%s\t%d\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), status, d["dst"], c["dst"],
                                               c["size"], sha, note)); out.flush()
    print(status, d["dst"], note, flush=True)
