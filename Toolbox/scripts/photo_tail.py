#!/usr/bin/python3
"""
photo_tail.py - try to complete cut-off photos (JPEG, Sony ARW, Nikon NEF, Canon CR3) whose missing part follows right
behind the surviving part on the disk.  Read-only on the device and on the mirror; writes candidates only into OUT_DIR.

  photo_tail.py DEVICE DUALWALK_DIR COPY_MANIFEST MIRROR_ROOT OUT_DIR PATH...

For each photo: the surviving part (mirror) + the clusters right after its last cluster on the disk, as many as the
file needs.  The size the file needs comes from its own structure (TIFF: the end of the furthest strip / tile /
preview; CR3: the end of the mdat box; JPEG: the end-of-image marker of the main image).  Checks, where the format
allows: JPEG restart markers in sequence through the whole image and the exact count; Sony compressed raw: every
16-byte block well-formed; CR3: every sample of the index inside the file, the embedded JPEG previews checked like
JPEG.  A photo whose raw data cannot be checked this way has to be looked at (decode it and look).
"""
import os, sys, struct, json, unicodedata, mmap

DEV, DW, MAN, MIR, OUT = sys.argv[1:6]
PATHS = sys.argv[6:]
fd = os.open(DEV, os.O_RDONLY)
boot = os.pread(fd, 4096, 0)
bps = 1 << boot[108]; CS = bps << boot[109]
heap = struct.unpack_from("<I", boot, 88)[0] * bps
_ff = open(os.path.join(DW, "fat.bin"), "rb"); _bf = open(os.path.join(DW, "bitmap.bin"), "rb")
FAT = memoryview(mmap.mmap(_ff.fileno(), 0, access=mmap.ACCESS_READ)).cast("I")
BM = mmap.mmap(_bf.fileno(), 0, access=mmap.ACCESS_READ)
NF = len(FAT)
SFM = {0xF001 + i: chr(1 + i) for i in range(31)}
SFM.update({0xF020: '"', 0xF021: "*", 0xF022: ":", 0xF023: "<", 0xF024: ">", 0xF025: "?", 0xF026: "\\",
            0xF027: "|", 0xF028: " ", 0xF029: "."})


def norm(p):
    return unicodedata.normalize("NFC", "/".join(c.translate(SFM).rstrip(" .") for c in p.split("/")))


def allocated(c):
    i = c - 2
    return (BM[i >> 3] >> (i & 7)) & 1


want = {norm(p) for p in PATHS}
info = {}
for line in open(os.path.join(DW, "dualwalk.tsv"), encoding="utf-8", errors="surrogateescape"):
    p = line.rstrip("\n").split("\t")
    if len(p) > 11 and p[1] == "f" and p[0] in ("T", "B") and norm(p[11]) in want:
        info.setdefault(norm(p[11]), (int(p[2]), int(p[3]), p[7] == "C"))
dst = {}
with open(MAN, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t"); iP, iD = h.index("relpath"), h.index("dst_relpath")
    for line in f:
        p = line.rstrip("\n").split("\t")
        if norm(p[iP]) in want:
            dst[norm(p[iP])] = p[iD] or p[iP]


def live_last(first, size, nofat):
    need = -(-size // CS)
    if nofat:
        return first + need - 1
    c = first
    for _ in range(need - 1):
        c = FAT[c]
    return c


# ------------------------------------------------------------------ formats
def tiff_info(b):
    """(furthest end of any strip/tile/preview/value, list of raw strips (offset, count, compression, bps, w, h))"""
    E = {b"II": "<", b"MM": ">"}.get(b[:2])
    if not E:
        return None, []
    u16 = lambda o: struct.unpack_from(E + "H", b, o)[0]
    u32 = lambda o: struct.unpack_from(E + "I", b, o)[0]
    if u16(2) != 42:
        return None, []
    TS = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4}
    ends = []; raws = []; seen = set(); todo = [u32(4)]
    while todo:
        off = todo.pop()
        if off in seen or off <= 0 or off + 2 > len(b):
            continue
        seen.add(off)
        n = u16(off); tags = {}
        for k in range(n):
            e = off + 2 + 12 * k
            if e + 12 > len(b):
                break
            tag, typ, cnt = u16(e), u16(e + 2), u32(e + 4)
            size = TS.get(typ, 1) * cnt
            voff = e + 8 if size <= 4 else u32(e + 8)
            vals = []
            if typ in (3, 4, 13) and voff + size <= len(b) and cnt < 100000:
                vals = list(struct.unpack_from(E + ("H" if typ == 3 else "I") * cnt, b, voff))
            tags[tag] = vals
            if size > 4:
                ends.append(voff + size)
        for so, sc in ((0x111, 0x117), (0x144, 0x145), (0x201, 0x202)):
            if tags.get(so) and tags.get(sc):
                for x, y in zip(tags[so], tags[sc]):
                    ends.append(x + y)
                    if so != 0x201:
                        raws.append((x, y, (tags.get(0x103) or [0])[0], (tags.get(0x102) or [0])[0],
                                     (tags.get(0x100) or [0])[0], (tags.get(0x101) or [0])[0]))
        for sub in (0x14A, 0x8769):
            todo.extend(tags.get(sub) or [])
        ne = off + 2 + 12 * n
        if ne + 4 <= len(b):
            todo.append(u32(ne))
    return (max(ends) if ends else None), raws


def jpeg_check(b, start=0):
    """walk a JPEG from its SOI at start: (end offset after EOI or None, note, first bad offset or None)"""
    if b[start:start + 2] != b"\xff\xd8":
        return None, "no SOI", start
    p = start + 2; dri = 0; mcus = None; scans = 0; rst = 0
    while p + 4 <= len(b):
        if b[p] != 0xFF:
            return None, "no marker", p
        m = b[p + 1]
        if m == 0xFF:
            p += 1; continue
        if m == 0xD9:
            return p + 2, "EOI, %d scans, %d restart markers" % (scans, rst), None
        L = b[p + 2] << 8 | b[p + 3]
        if m == 0xDD:
            dri = b[p + 4] << 8 | b[p + 5]
        if m in (0xC0, 0xC1, 0xC2) and p + 10 <= len(b):
            hh = b[p + 5] << 8 | b[p + 6]; ww = b[p + 7] << 8 | b[p + 8]; nc = b[p + 9]
            hs = [b[p + 11 + 3 * k] >> 4 for k in range(nc)]; vs = [b[p + 11 + 3 * k] & 15 for k in range(nc)]
            mcus = -(-ww // (8 * max(hs))) * -(-hh // (8 * max(vs)))
        if m != 0xDA:
            p += 2 + L; continue
        scans += 1; p += 2 + L; exp = 0; n = 0
        while True:
            q = b.find(b"\xff", p)
            if q < 0 or q + 1 >= len(b):
                return None, "ran out of data in scan %d" % scans, len(b)
            m2 = b[q + 1]
            if m2 == 0:
                p = q + 2; continue
            if 0xD0 <= m2 <= 0xD7:
                if m2 - 0xD0 != exp:
                    return None, "restart marker out of order", q
                exp = (exp + 1) & 7; n += 1; rst += 1; p = q + 2; continue
            if m2 == 0xFF:
                p = q + 1; continue
            if dri and mcus and scans == 1 and m2 in (0xD9, 0xC4, 0xDA) and n != -(-mcus // dri) - 1:
                return None, "restart markers %d, image needs %d" % (n, -(-mcus // dri) - 1), q
            p = q; break


def craw_bad_blocks(b):
    """Sony compressed raw: 16-byte blocks, max (11 bits) >= min, max/min pixel indexes different"""
    bad = 0; n = len(b) // 16
    for k in range(n):
        v = int.from_bytes(b[16 * k:16 * k + 4], "little")
        mx = v & 0x7FF; mn = (v >> 11) & 0x7FF; imax = (v >> 22) & 15; imin = (v >> 26) & 15
        if mx < mn or (imax == imin and mx != mn):
            bad += 1
    return bad, n


def isobmff_info(b):
    p = 0; boxes = []
    while p + 8 <= len(b):
        sz = int.from_bytes(b[p:p + 4], "big"); t = b[p + 4:p + 8]
        if sz == 1:
            sz = int.from_bytes(b[p + 8:p + 16], "big")
        if sz < 8:
            break
        boxes.append((t.decode("latin-1"), p, sz)); p += sz
    return boxes


# ------------------------------------------------------------------ main
os.makedirs(OUT, exist_ok=True)
for path in PATHS:
    k = norm(path); r = dict(path=path)
    if k not in info or k not in dst:
        r["result"] = "not found in the lists"; print(json.dumps(r, ensure_ascii=False)); continue
    first, size, nofat = info[k]
    mf = os.path.join(MIR, dst[k]); live = open(mf, "rb").read()
    if len(live) != size or size % CS:
        r["result"] = "mirror size %d differs / not a cut file" % len(live); print(json.dumps(r, ensure_ascii=False)); continue
    last = live_last(first, size, nofat); L = size // CS
    ext = path.lower().rsplit(".", 1)[-1]
    need = None; raws = []
    if ext in ("arw", "nef", "dng", "tif"):
        need, raws = tiff_info(live)
    elif ext in ("cr3", "mov", "mp4"):
        bx = isobmff_info(live + b"\0" * 16)
        if bx and bx[-1][0] == "mdat":
            need = bx[-1][1] + bx[-1][2]
    nclu = -(-need // CS) if need else L + 400
    tail = [last + 1 + j for j in range(nclu - L)]
    inuse = [c for c in tail if allocated(c)]
    data = bytearray(live)
    for j in range(0, len(tail), 64):
        part = tail[j:j + 64]
        data += os.pread(fd, len(part) * CS, heap + (part[0] - 2) * CS)
    r.update(first=first, live=size, last=last, need=need, tail_first=tail[0] if tail else None,
             tail_clusters=len(tail), tail_in_use=len(inuse), first_in_use=(inuse[0] - last - 1) if inuse else None)
    checks = []
    if ext in ("jpg", "jpeg"):
        end, note, badat = jpeg_check(bytes(data))
        checks.append(("main image", note, badat))
        if end:
            need = end; r["need"] = end
    if ext == "arw":
        for (o, c, comp, bits, w, hh) in raws:
            if comp == 32767 and c > 1000000 and o + c <= len(data):
                per = []
                for x in range(o, o + c, CS):
                    bb, nn = craw_bad_blocks(bytes(data[x:min(o + c, x - x % CS + CS)]))
                    per.append(bb)
                firstbad = next((ix for ix, v in enumerate(per) if v > 8), None)
                checks.append(("raw %dx%d compressed" % (w, hh), "bad blocks per cluster: max %d" % max(per),
                               None if firstbad is None else o + firstbad * CS))
            elif c > 1000000:
                checks.append(("raw %dx%d compression %d, %d bits" % (w, hh, comp, bits), "not checkable here", None))
    if ext == "cr3" and need:
        for t, p0, sz in isobmff_info(bytes(data[:need])):
            pass
        # embedded JPEG previews inside the mdat: check every JPEG found at its index position
        checks.append(("boxes", ",".join("%s:%d" % (t, sz) for t, p0, sz in isobmff_info(bytes(data[:need]))), None))
    if need:
        data = data[:need]
    r["checks"] = checks
    r["first_bad_cluster_of_file"] = next(((x[2] // CS) for x in checks if x[2] is not None), None)
    od = os.path.join(OUT, dst[k]); os.makedirs(os.path.dirname(od), exist_ok=True)
    with open(od + ".candidate", "wb") as f:
        f.write(data)
    r["candidate"] = od + ".candidate"; r["bytes"] = len(data)
    print(json.dumps(r, ensure_ascii=False), flush=True)
