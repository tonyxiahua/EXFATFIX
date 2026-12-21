#!/usr/bin/python3
"""
tar_scan.py - look for what is left of DELETED .tar archives in the FREE clusters of an exFAT volume.
The device is opened O_RDONLY; nothing is written except OUT.tsv.

Inside a tar every member starts with a 512-byte header ("ustar" at byte 257, octal checksum at 148).
The headers sit on 512-byte steps of the archive, so they are almost never at the start of a 256 KiB
cluster - the cluster-based free-space carver does not see them. This scan checks every 512-byte step.

  tar_scan.py DEVICE DUALWALK_DIR OUT.tsv FROM_CLUSTER TO_CLUSTER

Per header: byte offset, cluster, type, member path (pax 'path' applied), size, mtime, how many of the
clusters holding the member's data are still free, and whether the next header (or the end-of-archive
zero block) sits exactly where this member says it should - that is the proof that the data in between
was not overwritten.
"""
import os, sys, struct, time

DEV, DW, OUT = sys.argv[1:4]
LO, HI = int(sys.argv[4]), int(sys.argv[5])
fd = os.open(DEV, os.O_RDONLY)
boot = os.pread(fd, 4096, 0)[:512]
if boot != open(os.path.join(DW, "boot.bin"), "rb").read()[:512]:
    sys.exit("boot sector differs from the snapshot - wrong device?")
BPS = boot[108]; SPC = boot[109]
HEAP = struct.unpack_from("<I", boot, 88)[0] << BPS
CS = 1 << (BPS + SPC)
bm = open(os.path.join(DW, "bitmap.bin"), "rb").read()


def free(c):
    a = c - 2
    return not (bm[a >> 3] >> (a & 7)) & 1


def off(c):
    return HEAP + (c - 2) * CS


def octal(b):
    if b and b[0] & 0x80:                                   # base-256 (GNU) for big numbers
        v = 0
        for ch in b[1:]:
            v = (v << 8) | ch
        return v
    s = b.split(b"\0", 1)[0].strip()
    return int(s, 8) if s else 0


def header_ok(h):
    if h[257:262] != b"ustar":
        return False
    try:
        want = octal(h[148:156])
    except ValueError:
        return False
    s = sum(h[:148]) + 8 * 32 + sum(h[156:512])
    return s == want


def pax_records(data):
    out = {}; i = 0
    while i < len(data):
        sp = data.find(b" ", i)
        if sp < 0:
            break
        try:
            n = int(data[i:sp])
        except ValueError:
            break
        if n <= 0:
            break
        rec = data[sp + 1:i + n - 1]
        if b"=" in rec:
            k, v = rec.split(b"=", 1)
            out[k.decode("utf-8", "replace")] = v.decode("utf-8", "replace")
        i += n
    return out


def read_at(pos, n):
    """aligned raw read of [pos, pos+n)"""
    a = pos - pos % 4096
    b = pos + n; b += (-b) % 4096
    return os.pread(fd, b - a, a)[pos - a:pos - a + n]


rows = []
t0 = time.time(); scanned = 0
c = LO
while c < HI:
    if not free(c):
        c += 1; continue
    s = c
    while c < HI and free(c):
        c += 1
    run_s, run_e = s, c                                     # free run [run_s, run_e)
    k = run_s
    while k < run_e:
        n = min(32, run_e - k)
        d = os.pread(fd, n * CS, off(k))
        scanned += len(d)
        i = d.find(b"ustar")
        while i >= 0:
            h0 = i - 257
            if h0 >= 0 and h0 % 512 == 0 and h0 + 512 <= len(d) and header_ok(d[h0:h0 + 512]):
                rows.append(off(k) + h0)
            i = d.find(b"ustar", i + 1)
        k += n
    if len(rows) and len(rows) % 500 == 0:
        print("%.0fs scanned %.1f GB, %d headers" % (time.time() - t0, scanned / 1e9, len(rows)), flush=True)

print("%.0fs scanned %.1f GB of free clusters in [%d, %d), %d headers" % (time.time() - t0, scanned / 1e9, LO, HI, len(rows)), flush=True)

hdrset = set(rows)
with open(OUT, "w", encoding="utf-8") as o:
    o.write("hdr_offset\tcluster\ttype\tpath\tsize\tmtime\tdata_clusters\tdata_free\tnext_ok\n")
    pax = {}
    tot_ok = 0; bytes_ok = 0
    for pos in sorted(rows):
        h = read_at(pos, 512)
        typ = chr(h[156]) if h[156] else "0"
        name = h[0:100].split(b"\0", 1)[0]
        prefix = h[345:500].split(b"\0", 1)[0]
        path = ((prefix + b"/" + name) if prefix else name).decode("utf-8", "replace")
        size = octal(h[124:136]); mtime = octal(h[136:148])
        if typ in ("x", "g"):
            pax = pax_records(read_at(pos + 512, min(size, 65536))) if typ == "x" else {}
        else:
            if "path" in pax:
                path = pax["path"]
            if "size" in pax:
                try:
                    size = int(pax["size"])
                except ValueError:
                    pass
            if "mtime" in pax:
                try:
                    mtime = int(float(pax["mtime"]))
                except ValueError:
                    pass
            pax = {}
        a = pos + 512; b = a + size
        c1 = (a - HEAP) // CS + 2; c2 = (max(b, a + 1) - 1 - HEAP) // CS + 2
        nfree = sum(1 for cc in range(c1, c2 + 1) if free(cc)) if size else 0
        ncl = (c2 - c1 + 1) if size else 0
        nxt = a + size + ((-size) % 512)
        if nxt in hdrset:
            nok = "next_header"
        else:
            z = read_at(nxt, 1024) if free((nxt - HEAP) // CS + 2) else b"x"
            nok = "end_of_archive" if z == bytes(1024) else "no"
        if typ not in ("x", "g") and size and nfree == ncl and nok != "no":
            tot_ok += 1; bytes_ok += size
        o.write("%d\t%d\t%s\t%s\t%d\t%s\t%d\t%d\t%s\n" % (
            pos, (pos - HEAP) // CS + 2, typ, path.replace("\t", " ").replace("\n", " "), size,
            time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mtime)) if mtime else "-", ncl, nfree, nok))
print("members whose data is all in free clusters and ends where the archive says: %d, %.2f GB" % (tot_ok, bytes_ok / 1e9))
