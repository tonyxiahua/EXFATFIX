#!/usr/bin/python3
"""
free_survey.py - READ-ONLY look at what sits in the space the allocation bitmap calls free.

  free_survey.py DEVICE DUALWALK_DIR ANALYSIS_DIR OUT.tsv [--inner N] [--min-inner CLUSTERS]

For every free run (minus clusters that some directory entry still references) it reads the
first 16 KiB of the run's first cluster and classifies it by file signature; for runs of at
least --min-inner clusters it also samples N evenly spaced clusters inside the run.
"""
import os, sys, struct, time, json, collections

dev, dwdir, andir, outp = sys.argv[1:5]
INNER = 32; MIN_INNER = 4096
a = sys.argv[5:]
while a:
    if a[0] == "--inner": INNER = int(a[1]); a = a[2:]
    elif a[0] == "--min-inner": MIN_INNER = int(a[1]); a = a[2:]
    else: sys.exit("bad arg " + a[0])

boot = open(os.path.join(dwdir, "boot.bin"), "rb").read()
heap = struct.unpack_from("<I", boot, 88)[0] * (1 << boot[108]); cc = struct.unpack_from("<I", boot, 92)[0]
CS = (1 << boot[108]) << boot[109]
WRAP_FIRST = (((1 << 44) - heap) + CS - 1) // CS + 2
bm = bytearray(open(os.path.join(dwdir, "bitmap.bin"), "rb").read())
# treat clusters that are referenced by an entry (but free in the bitmap) as used
with open(os.path.join(andir, "unalloc_refs.tsv")) as f:
    f.readline()
    for line in f:
        p = line.split("\t"); s = int(p[0]); n = int(p[1])
        for c in range(s, s + n):
            bm[(c - 2) >> 3] |= 1 << ((c - 2) & 7)

runs = []; start = None; nb = len(bm); i = 0
while i < nb:
    v = bm[i]
    if v == 0xFF:
        if start is not None: runs.append((start, i * 8 - start)); start = None
        j = i + 1
        while j < nb and bm[j] == 0xFF: j += 1
        i = j; continue
    if v == 0:
        if start is None: start = i * 8
        i += 1; continue
    for k in range(8):
        if not (v >> k) & 1:
            if start is None: start = i * 8 + k
        elif start is not None:
            runs.append((start, i * 8 + k - start)); start = None
    i += 1
if start is not None: runs.append((start, nb * 8 - start))
runs = [(s + 2, min(n, cc + 2 - (s + 2))) for s, n in runs if s + 2 < cc + 2]
print(f"free runs: {len(runs)}  clusters: {sum(n for s, n in runs)}", flush=True)

fd = os.open(dev, os.O_RDONLY)


def head(c, n=16384):
    return os.pread(fd, n, heap + (c - 2) * CS)


def classify(b):
    if not any(b):
        return "ZERO"
    h = b[:16]
    if b[4:8] == b"ftyp":
        return "ISO-BMFF:" + b[8:12].decode("latin-1").strip()
    if b[4:8] in (b"moov", b"mdat", b"wide", b"free", b"skip", b"uuid", b"moof"):
        return "ISO-BMFF-box:" + b[4:8].decode("latin-1")
    if b[4:8] in (b"RED2", b"RED1"):
        return "R3D"
    if b[:3] == b"\xff\xd8\xff":
        return "JPEG"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    if b[:4] == b"RIFF":
        return "RIFF:" + b[8:12].decode("latin-1").strip()
    if b[:4] in (b"II*\x00", b"MM\x00*"):
        return "TIFF/RAW"
    if b[:15] == b"FUJIFILMCCD-RAW":
        return "RAF"
    if b[:4] == b"\x06\x0e\x2b\x34":
        return "MXF"
    if b[:4] == b"PK\x03\x04":
        return "ZIP"
    if b[:5] == b"%PDF-":
        return "PDF"
    if b[:6] == b"bplist":
        return "bplist"
    if b[:4] == b"\x00\x05\x16\x07":
        return "AppleDouble"
    if b[:15] == b"SQLite format 3":
        return "SQLite"
    if b[:5] == b"<?xml" or b[:8] == b"\xef\xbb\xbf<?xml":
        return "XML"
    if b[:4] == b"XSym":
        return "XSym"
    if b[:2] == b"\x1f\x8b":
        return "gzip"
    if b[:4] == b"8BPS":
        return "PSD"
    if b[:4] == b"fLaC":
        return "FLAC"
    if b[:3] == b"ID3":
        return "MP3"
    if b[:4] == b"BRAW" or b[4:8] == b"bmdf":
        return "BRAW"
    # directory cluster?
    if b[0] == 0x85 and b[32] == 0xC0 and b[64] == 0xC1:
        return "EXFAT-DIR"
    if b[:4] == b"\x00\x00\x00\x00":
        return "nonzero(leading zeros)"
    txt = sum(1 for x in b[:512] if 9 <= x < 127)
    if txt > 490:
        return "text"
    return "data"


t0 = time.time()
out = open(outp, "w")
out.write("start\tclusters\tregion\thead\tinner_zero\tinner_nonzero\tinner_classes\n")
agg = collections.defaultdict(lambda: [0, 0])
inner_tot = collections.Counter()
for idx, (s, n) in enumerate(runs):
    region = "HIGH" if s >= WRAP_FIRST else "low"
    try:
        cl = classify(head(s))
    except OSError as e:
        cl = f"READERR{e.errno}"
    iz = inz = 0; ic = collections.Counter()
    if n >= MIN_INNER:
        for k in range(1, INNER + 1):
            c = s + (n * k) // (INNER + 1)
            try:
                kc = classify(head(c, 4096))
            except OSError as e:
                kc = "READERR"
            if kc == "ZERO": iz += 1
            else: inz += 1; ic[kc] += 1
        inner_tot[(region, "zero")] += iz; inner_tot[(region, "nonzero")] += inz
    out.write(f"{s}\t{n}\t{region}\t{cl}\t{iz}\t{inz}\t{json.dumps(dict(ic))}\n")
    g = agg[(region, cl)]; g[0] += 1; g[1] += n
    if idx % 2000 == 0:
        print(f"[{time.time() - t0:6.1f}s] {idx}/{len(runs)}", flush=True)
out.close()
print(f"done in {time.time() - t0:.0f}s")
for (region, cl), (r, c) in sorted(agg.items(), key=lambda kv: (kv[0][0], -kv[1][1])):
    print(f"  {region:4} {cl:28} runs {r:6}  clusters {c:9}  {c * CS / 1e9:10.2f} GB")
print("inner samples of big runs:", dict(inner_tot))
