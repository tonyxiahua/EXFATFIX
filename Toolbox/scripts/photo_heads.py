#!/usr/bin/python3
"""
photo_heads.py - find the rest of a cut-off photo when it does not lie right behind the surviving part.  After the cut,
the rest of an exFAT file is the head of an old free chain (its FAT links survive).  Reads the first 64 KB of every
old free chain head once, keeps the heads whose data continues the photo's own data exactly, then checks the whole
rest of the photo along that chain.  Read-only on the device and the mirror; writes only into OUT_DIR.

  photo_heads.py DEVICE DUALWALK_DIR COPY_MANIFEST MIRROR_ROOT OUT_DIR PATH...

Continuation tests at the head:
  JPEG inside a header segment: the next marker exactly where the segment says it ends, and every marker after it
  JPEG inside the image data: every 0xFF byte followed by 0x00 or by the restart marker that comes next in sequence
  Sony compressed raw: every 16-byte block well-formed, and the pixel rows go on smoothly from the rows above the cut
Whole-file check along the chain: JPEG walked from start to end-of-image with every restart marker in sequence and the
exact number of them, then decoded; raw: every block well-formed to the end of the strip.  Each file found is written
as OUT_DIR/<folder>/<name>.foundN.<ext>, with a JSON line per photo on stdout.
"""
import os, sys, json, pickle, io, time, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
PATHS = sys.argv[6:]
sys.argv = sys.argv[:6]                       # photo_tail.py (imported for its helpers) then works on no paths
spec = importlib.util.spec_from_file_location("pt", os.path.join(HERE, "photo_tail.py"))
pt = importlib.util.module_from_spec(spec); spec.loader.exec_module(pt)
DEV, DW, MAN, MIR, OUT = sys.argv[1:6]
fd, CS, heap, FAT, NF, allocated = pt.fd, pt.CS, pt.heap, pt.FAT, pt.NF, pt.allocated
READ = 65536

want = {pt.norm(p) for p in PATHS}
info = {}; dst = {}
for line in open(os.path.join(DW, "dualwalk.tsv"), encoding="utf-8", errors="surrogateescape"):
    p = line.rstrip("\n").split("\t")
    if len(p) > 11 and p[1] == "f" and p[0] in ("T", "B") and pt.norm(p[11]) in want:
        info.setdefault(pt.norm(p[11]), (int(p[2]), int(p[3]), p[7] == "C"))
with open(MAN, encoding="utf-8", errors="surrogateescape") as f:
    h = f.readline().rstrip("\n").split("\t"); iP, iD = h.index("relpath"), h.index("dst_relpath")
    for line in f:
        p = line.rstrip("\n").split("\t")
        if pt.norm(p[iP]) in want:
            dst[pt.norm(p[iP])] = p[iD] or p[iP]


# ------------------------------------------------------------------ JPEG
def entropy_ok(blk, p, exp, need_rst):
    """from offset p of blk, inside image data: every 0xFF is stuffing (00) or the next restart marker"""
    seen = 0
    while True:
        q = blk.find(b"\xff", p)
        if q < 0 or q + 1 >= len(blk):
            return seen > 0 or not need_rst
        m2 = blk[q + 1]
        if m2 == 0:
            p = q + 2
        elif m2 == 0xD0 + exp:
            exp = (exp + 1) & 7; seen += 1; p = q + 2
        elif m2 == 0xFF:
            p = q + 1
        elif m2 == 0xD9 or m2 in (0xC4, 0xDA, 0xDD):     # end of image / next scan of a progressive JPEG
            return True
        else:
            return False


def jpeg_state(b):
    """walk the JPEG to the end of b: ('seg', offset of the next marker) or ('scan', next restart index, ends on FF)"""
    p = 2
    while p + 4 <= len(b):
        if b[p] != 0xFF:
            return ("bad", p)
        m = b[p + 1]
        if m == 0xFF:
            p += 1; continue
        if m == 0xD9:
            return ("end", p)
        L = b[p + 2] << 8 | b[p + 3]
        if m != 0xDA:
            p += 2 + L; continue
        p += 2 + L; exp = 0
        while True:
            q = b.find(b"\xff", p)
            if q < 0:
                return ("scan", exp, False)
            if q + 1 >= len(b):
                return ("scan", exp, True)
            m2 = b[q + 1]
            if m2 == 0 or m2 == 0xFF:
                p = q + (2 if m2 == 0 else 1); continue
            if 0xD0 <= m2 <= 0xD7:
                exp = (m2 - 0xD0 + 1) & 7; p = q + 2; continue
            p = q; break
    return ("seg", p)


def jpeg_cont(t, blk):
    st = t["state"]
    if st[0] == "scan":
        exp = st[1]; p = 0
        if st[2]:
            if blk[0] == 0:
                p = 1
            elif blk[0] == 0xD0 + exp:
                exp = (exp + 1) & 7; p = 1
            else:
                return False
        return entropy_ok(blk, p, exp, True)
    if st[0] != "seg":
        return False
    p = st[1] - len(t["live"]); n = 0
    while p + 4 <= len(blk):
        if blk[p] != 0xFF or blk[p + 1] in (0x00, 0xFF) or 0xD0 <= blk[p + 1] <= 0xD8:
            return False
        m = blk[p + 1]; L = blk[p + 2] << 8 | blk[p + 3]; n += 1
        if m == 0xD9:
            return n >= 1
        if L < 2:
            return False
        if m == 0xDA:
            return entropy_ok(blk, p + 2 + L, 0, False)
        p += 2 + L
    return n >= 1 or p >= len(blk)


# ------------------------------------------------------------------ Sony compressed raw
def craw_rows(b, W, y0, n):
    rows = []
    for y in range(y0, y0 + n):
        d = b[y * W:(y + 1) * W]
        if len(d) < W:
            break
        row = [0] * W; col = 0; dp = 0
        while col < W - 30 and dp + 16 <= W:
            v = int.from_bytes(d[dp:dp + 4], "little")
            mx = v & 0x7FF; mn = (v >> 11) & 0x7FF; imax = (v >> 22) & 15; imin = (v >> 26) & 15
            sh = 0
            while sh < 4 and (0x80 << sh) <= mx - mn:
                sh += 1
            bit = 30; pix = []
            for i in range(16):
                if i == imax:
                    pix.append(mx)
                elif i == imin:
                    pix.append(mn)
                else:
                    x = ((int.from_bytes(d[dp + (bit >> 3):dp + (bit >> 3) + 2], "little") >> (bit & 7)) & 0x7F) << sh
                    pix.append(min(0x7FF, x + mn)); bit += 7
            for i in range(16):
                if col < W:
                    row[col] = pix[i]
                col += 2
            col -= 1 if col & 1 else 31
            dp += 16
        rows.append(row)
    return rows


def rdiff(rows):
    return sum(sum(abs(x - y) for x, y in zip(rows[i], rows[i - 2])) / len(rows[i]) for i in range(2, len(rows))) / (len(rows) - 2)


def arw_cont(t, blk):
    for k in range(t["phase"], 16384, 16):
        v = int.from_bytes(blk[k:k + 4], "little")
        mx = v & 0x7FF; mn = (v >> 11) & 0x7FF; imax = (v >> 22) & 15; imin = (v >> 26) & 15
        if mx < mn or (imax == imin and mx != mn):
            return False
    o = t["strip"][0]; W = t["W"]; y = t["y_cut"]
    rows = craw_rows(t["live"][o:] + blk, W, y - 2, 7)
    if len(rows) < 7:
        return False
    d = rdiff(rows)
    t.setdefault("row_diffs", {})[len(t["cands"])] = round(d, 1)
    return d <= max(1.5 * t["base"], 12)      # self-test: the right cluster ~1.0x, the next burst shot 1.8-2.8x


# ------------------------------------------------------------------ prepare
tasks = []
for path in PATHS:
    k = pt.norm(path)
    if k not in info or k not in dst:
        print(json.dumps(dict(path=path, result="not in the lists"), ensure_ascii=False)); continue
    first, size, nofat = info[k]
    live = open(os.path.join(MIR, dst[k]), "rb").read()
    ext = path.lower().rsplit(".", 1)[-1]
    t = dict(path=path, key=k, live=live, size=size, ext=ext, cands=[], row_ok=[])
    if ext in ("jpg", "jpeg"):
        t["state"] = jpeg_state(live); t["test"] = jpeg_cont
    elif ext == "arw":
        need, raws = pt.tiff_info(live)
        raw = [r for r in raws if r[2] == 32767 and r[1] > 1000000]
        if not raw:
            print(json.dumps(dict(path=path, result="raw format not checkable"), ensure_ascii=False)); continue
        o, c, comp, bits, w, hh = raw[0]
        rel = size - o
        t.update(need=need, strip=(o, c), W=w, phase=(-rel) % 16, y_cut=rel // w, test=arw_cont)
        t["base"] = rdiff(craw_rows(live[o:], w, rel // w - 8, 7))
    else:
        print(json.dumps(dict(path=path, result="format not handled here"), ensure_ascii=False)); continue
    tasks.append(t)
    print(json.dumps(dict(path=path, prepared={x: (t[x] if x != "state" else list(t[x])) for x in
                                               ("state", "need", "W", "phase", "y_cut", "base") if x in t}),
                     ensure_ascii=False), flush=True)

HEADS = sorted(set(c[0] for c in pickle.load(open(os.path.join(DW, "chains_cache.pkl"), "rb"))))
HEADS = HEADS[:int(os.environ.get("PH_LIMIT", "0")) or None]        # PH_LIMIT=n: a quick test on the first n heads
t0 = time.time(); scanned = 0
for h in HEADS:
    if allocated(h):
        continue
    blk = os.pread(fd, READ, heap + (h - 2) * CS); scanned += 1
    for t in tasks:
        if t["test"](t, blk):
            t["cands"].append(h)
print(json.dumps(dict(heads_scanned=scanned, took_s=round(time.time() - t0)), ensure_ascii=False), flush=True)


def chain_from(h, n):
    out = [h]; c = h
    while len(out) < n:
        nx = FAT[c]
        if not (2 <= nx < NF) or allocated(nx):
            break
        out.append(nx); c = nx
    return out


for t in tasks:
    res = dict(path=t["path"], passed_quick_test=len(t["cands"]), heads=t["cands"][:20], found=[])
    if t.get("row_diffs"):
        res["row_diffs"] = t["row_diffs"]; res["row_diff_above_cut"] = round(t["base"], 1)
    for h in t["cands"][:100]:
        n = -(-(-(-t["need"] // 4096) * 4096 - t["size"]) // CS) if t.get("need") else 120
        ch = chain_from(h, n)
        data = t["live"] + b"".join(os.pread(fd, CS, heap + (c - 2) * CS) for c in ch)
        if t["ext"] in ("jpg", "jpeg"):
            end, note, badat = pt.jpeg_check(data)
            if not end:
                res.setdefault("rejected", []).append([h, len(ch), note]); continue
            try:
                from PIL import Image
                im = Image.open(io.BytesIO(data[:end])); im.load(); sz = im.size
            except Exception as e:
                res.setdefault("rejected", []).append([h, len(ch), "does not decode: %s" % e]); continue
            data = data[:end]; f = dict(head=h, chain=len(ch), bytes=end, note=note + ", decodes", size=sz)
        else:
            o, c = t["strip"]
            if len(data) < t["need"]:
                res.setdefault("rejected", []).append([h, len(ch), "chain too short"]); continue
            bad, nb = pt.craw_bad_blocks(data[o:o + c])
            if bad > nb // 5000:
                res.setdefault("rejected", []).append([h, len(ch), "raw blocks bad %d of %d" % (bad, nb)]); continue
            # Sony pads ARW files to a multiple of 4096 bytes (checked on the intact ones in the same folder)
            data = data[:-(-t["need"] // 4096) * 4096]
            f = dict(head=h, chain=len(ch), bytes=len(data), note="raw blocks bad %d of %d" % (bad, nb))
        d, n_ = os.path.split(dst[t["key"]]); stem, ext = os.path.splitext(n_)
        od = os.path.join(OUT, d, "%s.found%d%s" % (stem, len(res["found"]) + 1, ext))
        os.makedirs(os.path.dirname(od), exist_ok=True)
        with open(od, "wb") as fo:
            fo.write(data)
        f["file"] = od; res["found"].append(f)
    print(json.dumps(res, ensure_ascii=False), flush=True)
