#!/usr/bin/python3
"""
headscan.py - READ-ONLY: look at the first bytes of each cluster in a range and list the clusters that
start with a known file signature (a file always starts on a cluster boundary).

  headscan.py DEVICE START COUNT [--dump CLUSTER]... [--quiet]

Prints one line per recognised file start (cluster, distance from the previous start, type, details),
and a summary. --dump prints a hex dump + printable strings of the first 1024 bytes of a cluster.
"""
import os, sys, struct, time, re

dev = sys.argv[1]; START = int(sys.argv[2]); COUNT = int(sys.argv[3])
dumps = []; quiet = False
a = sys.argv[4:]
while a:
    if a[0] == "--dump": dumps.append(int(a[1])); a = a[2:]
    elif a[0] == "--quiet": quiet = True; a = a[1:]
    else: raise SystemExit("bad arg " + a[0])
fd = os.open(dev, os.O_RDONLY)
boot = os.pread(fd, 4096, 0)
assert boot[3:11] == b"EXFAT   "
bps = 1 << boot[108]; CS = bps << boot[109]
heap = struct.unpack_from("<I", boot, 88)[0] * bps
cc = struct.unpack_from("<I", boot, 92)[0]


def head(c, n=4096):
    return os.pread(fd, n, heap + (c - 2) * CS)


def sig(b):
    if b[4:8] == b"ftyp": return "ftyp:" + b[8:12].decode("latin-1").strip()
    if b[4:8] in (b"RED2", b"RED1"): return "R3D"
    if b[:3] == b"\xff\xd8\xff": return "JPEG"
    if b[4:8] in (b"wide", b"mdat", b"moov", b"free", b"skip") and b[0] == 0: return "qtbox:" + b[4:8].decode("latin-1")
    if b[:4] == b"RIFF": return "RIFF:" + b[8:12].decode("latin-1").strip()
    if b[:4] in (b"II*\x00", b"MM\x00*"): return "TIFF/RAW"
    if b[:15] == b"FUJIFILMCCD-RAW": return "RAF"
    if b[:4] == b"\x00\x05\x16\x07": return "AppleDouble"
    if b[:5] == b"<?xml" or b[:8] == b"\xef\xbb\xbf<?xml": return "XML"
    if b[:8] == b"\x89PNG\r\n\x1a\n": return "PNG"
    if b[:4] == b"PK\x03\x04": return "ZIP"
    if b[:4] == b"8BPS": return "PSD"
    if b[:6] == b"bplist": return "bplist"
    if b[:4] == b"\x06\x0e\x2b\x34": return "MXF"
    if b[0] == 0x85 and b[32] == 0xC0 and b[64] == 0xC1: return "EXFAT-DIR"
    if not any(b): return "ZERO"
    return None


def detail(kind, b):
    if kind == "JPEG":
        m = re.search(rb"(20\d\d:\d\d:\d\d \d\d:\d\d:\d\d)", b)
        mk = re.search(rb"(Canon[ -~]{0,24}|NIKON[ -~]{0,20}|SONY|FUJIFILM|DJI|Apple)", b)
        return (m.group(1).decode() if m else "") + " " + (mk.group(1).decode("latin-1").strip() if mk else "")
    if kind == "R3D":
        s = re.findall(rb"[A-Za-z0-9_\-\.]{6,}", b[:2048])
        return " ".join(x.decode() for x in s[:8])
    if kind.startswith("ftyp"):
        sz = struct.unpack(">I", b[:4])[0]
        nxt = b[sz + 4: sz + 8].decode("latin-1") if sz + 8 <= len(b) else "?"
        return f"ftypsize={sz} next={nxt!r}"
    if kind == "XML":
        return b[:90].decode("latin-1").replace("\n", " ").replace("\r", " ")
    if kind == "RIFF":
        return str(struct.unpack_from("<I", b, 4)[0])
    return ""


for c in dumps:
    b = head(c, 4096)
    print(f"--- cluster {c} first 512 bytes")
    for i in range(0, 512, 32):
        print(f"  {i:04x}  {b[i:i + 32].hex(' ')}  {''.join(chr(x) if 32 <= x < 127 else '.' for x in b[i:i + 32])}")
    print("  strings:", [x.decode() for x in re.findall(rb"[ -~]{5,}", b)[:40]])
t0 = time.time(); counts = {}; prev = None; n_none = 0
for c in range(START, min(START + COUNT, cc + 2)):
    b = head(c)
    k = sig(b)
    if k is None:
        n_none += 1; continue
    counts[k] = counts.get(k, 0) + 1
    if not quiet and k != "ZERO":
        print(f"  {c:>9} {('+' + str(c - prev)) if prev else '':>8}  {k:14} {detail(k, b)[:150]}")
    if k != "ZERO": prev = c
print(f"scanned {min(COUNT, cc + 2 - START)} clusters from {START} in {time.time() - t0:.1f}s: starts={counts} other={n_none}")
