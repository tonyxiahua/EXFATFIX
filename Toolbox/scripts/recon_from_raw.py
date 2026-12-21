#!/usr/bin/python3
"""
recon_from_raw.py - rebuild a whole free-space file whose pieces were carved separately (e.g. a camera JPEG whose
main image and embedded preview were carved as two files), by reading its contiguous clusters straight from the
exFAT device (read-only) and proving that every byte we already have in the carved pieces is identical.

  recon_from_raw.py DEVICE DUALWALK_DIR OUT_DIR LOG  SPEC [SPEC ...]
  SPEC = FIRST_CARVED_PATH:TOTAL_LENGTH[:OTHER_CARVED_PATH ...]

The first cluster is the number in FIRST_CARVED_PATH's file name; every carved piece is placed at
(its cluster number - first cluster) * cluster size and compared byte for byte with what the device holds there.
Only when all pieces match is OUT_DIR/<first cluster>_whole.<ext> written (via .partial, never overwriting).
Nothing is ever written to DEVICE.
"""
import os, sys, struct, json, hashlib, time

DEV, DW, OUT, LOG = sys.argv[1:5]
SPECS = sys.argv[5:]
fd = os.open(DEV, os.O_RDONLY)
boot = os.pread(fd, 4096, 0)
if boot[3:11] != b"EXFAT   ":
    sys.exit("not an exFAT volume")
if boot[:512] != open(os.path.join(DW, "boot.bin"), "rb").read()[:512]:
    sys.exit("boot sector differs from the snapshot - refusing")
bps = 1 << boot[108]; CS = bps << boot[109]
heap = struct.unpack_from("<I", boot, 88)[0] * bps
bitmap = open(os.path.join(DW, "bitmap.bin"), "rb").read()


def allocated(c):
    a = c - 2
    return bool(bitmap[a >> 3] >> (a & 7) & 1)


def raw(off, n, align=4096):
    a = off - off % align
    e = off + n; e += (-e) % align
    b = os.pread(fd, e - a, a)
    return b[off - a: off - a + n]


def cl(path):
    return int(os.path.splitext(os.path.basename(path))[0].split("_")[0].split(".")[0])


for spec in SPECS:
    parts = spec.split(":")
    first, total, others = parts[0], int(parts[1]), parts[2:]
    c0 = cl(first)
    ncl = (total + CS - 1) // CS
    row = dict(first=first, total=total, first_cluster=c0, clusters=ncl,
               allocated_now=[c for c in range(c0, c0 + ncl) if allocated(c)])
    data = raw(heap + (c0 - 2) * CS, total)
    checks = []; ok = len(data) == total
    for p in [first] + others:
        off = (cl(p) - c0) * CS
        piece = open(p, "rb").read()
        n = min(len(piece), total - off)
        same = n > 0 and data[off:off + n] == piece[:n]
        checks.append(dict(piece=os.path.basename(p), at=off, bytes=len(piece), compared=n, identical=same))
        ok = ok and same
    covered = set()
    for ch in checks:
        covered.update(range(ch["at"] // 512, (ch["at"] + ch["compared"] + 511) // 512))
    row.update(checks=checks, bytes_only_from_device=total - sum(ch["compared"] for ch in checks))
    ext = os.path.splitext(first)[1]
    dst = os.path.join(OUT, "%09d_whole%s" % (c0, ext))
    if not ok:
        row.update(result="MISMATCH - not written")
    elif os.path.lexists(dst) or os.path.lexists(dst + ".partial"):
        row.update(result="exists - not written", file=dst)
    else:
        with open(dst + ".partial", "wb") as f:
            f.write(data)
        os.rename(dst + ".partial", dst)
        row.update(result="written", file=dst, sha256=hashlib.sha256(data).hexdigest())
    row["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps(row, ensure_ascii=False), flush=True)
os.close(fd)
