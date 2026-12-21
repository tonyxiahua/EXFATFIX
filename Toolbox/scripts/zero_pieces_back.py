#!/usr/bin/python3
"""
zero_pieces_back.py - read-only.  For missing 0-byte videos whose index (moov at the end of the file) was found on the
disk but no start piece (zero_pieces_survey.py rows without a start piece), look at the disk in front of the index:
if the file was stored in one piece, it began at the cluster boundary just far enough in front of the index for all
of its data (the index lists every chunk's offset; chunk sizes come from the sample tables).

  zero_pieces_back.py DEVICE SURVEY.tsv OUT.tsv [--folder-shift FOLDER=SECONDS:start|end ...]

Only rows whose time shift is the one given for their folder are taken (the camera clock differs from the file times
by one fixed amount per folder); without --folder-shift every row is taken.
Per row: last chunk end (= where the index should start), the cluster where the file would begin, what is there
(first 12 bytes; 'ftyp' = a file start), how many clusters from there to the index are in use now (bitmap of
12-02), and which carved piece covers the start cluster.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, csv, struct, bisect, re, argparse

ap = argparse.ArgumentParser()
ap.add_argument("device"); ap.add_argument("survey"); ap.add_argument("out")
ap.add_argument("--folder-shift", action="append", default=[])
A = ap.parse_args()
W = RP.WORK; LG = W + "/logs"
boot = open(LG + "/dualwalk1/boot.bin", "rb").read(512)
BPS = 1 << boot[108]; CS = BPS << boot[109]; HEAP = struct.unpack_from("<I", boot, 88)[0] * BPS
fd = os.open(A.device, os.O_RDONLY)
BM = open(LG + "/dualwalk1/bitmap.bin", "rb").read()
csv.field_size_limit(1 << 30)
FS = {}
for x in A.folder_shift:
    k, v = x.split("="); s, m = v.split(":"); FS[k] = (int(s), m)


def raw(off, n):
    a = off - off % 4096; e = off + n; e += (-e) % 4096
    return os.pread(fd, e - a, a)[off - a: off - a + n]


def coff(c):
    return HEAP + (c - 2) * CS


def used(c):
    i = c - 2
    return (BM[i >> 3] >> (i & 7)) & 1


def boxes(b, o, e):
    while o + 8 <= e:
        sz, t = struct.unpack(">I4s", b[o:o + 8]); hs = 8
        if sz == 1:
            sz = struct.unpack(">Q", b[o + 8:o + 16])[0]; hs = 16
        if sz < hs or o + sz > e:
            return
        yield t, o, hs, sz
        o += sz


def chunk_extents(b):
    """(lowest chunk offset, highest chunk end) over all tracks"""
    lo, hi = None, 0
    for t, o, hs, sz in boxes(b, 8, len(b)):
        if t != b"trak":
            continue
        tab = {}
        def walk(o2, e2):
            for t2, oo, hs2, sz2 in boxes(b, o2, e2):
                if t2 in (b"mdia", b"minf", b"stbl"):
                    walk(oo + hs2, oo + sz2)
                elif t2 in (b"stsz", b"stsc", b"stco", b"co64"):
                    tab[t2] = b[oo + hs2: oo + sz2]
        walk(o + hs, o + sz)
        if b"stsz" not in tab or b"stsc" not in tab or not (b"stco" in tab or b"co64" in tab):
            continue
        z = tab[b"stsz"]; ssz, n = struct.unpack(">II", z[4:12])
        sizes = [ssz] * n if ssz else list(struct.unpack(">%dI" % n, z[12:12 + 4 * n]))
        s = tab[b"stsc"]; ne = struct.unpack(">I", s[4:8])[0]
        ent = [struct.unpack(">III", s[8 + 12 * i: 20 + 12 * i]) for i in range(ne)]
        if b"co64" in tab:
            c = tab[b"co64"]; nc = struct.unpack(">I", c[4:8])[0]; offs = struct.unpack(">%dQ" % nc, c[8:8 + 8 * nc])
        else:
            c = tab[b"stco"]; nc = struct.unpack(">I", c[4:8])[0]; offs = struct.unpack(">%dI" % nc, c[8:8 + 4 * nc])
        k = 0
        for ci in range(nc):
            per = 0
            for j, (fc, spc, _) in enumerate(ent):
                nxt = ent[j + 1][0] if j + 1 < len(ent) else 1 << 62
                if fc <= ci + 1 < nxt:
                    per = spc; break
            ln = sum(sizes[k:k + per]); k += per
            lo = offs[ci] if lo is None else min(lo, offs[ci]); hi = max(hi, offs[ci] + ln)
    return lo, hi


EXT = []
for r in csv.DictReader(open(LG + "/carve1/carve1.manifest.tsv", encoding="utf-8", errors="surrogateescape"), delimiter="\t"):
    if not r["dst"]:
        continue
    fc, n = int(r["first_cluster"]), int(r["clusters"])
    m = re.search(r"stored in \d+ pieces: ([0-9+ ]+)", r["notes"])
    pieces = [tuple(map(int, p.split("+"))) for p in m.group(1).split()] if m else [(fc, n)]
    k = 0
    for a, ln in pieces:
        EXT.append((a, ln, r["dst"], k, r["type"], r["status"])); k += ln
EXT.sort(); KEYS = [e[0] for e in EXT]


def piece(c):
    i = bisect.bisect_right(KEYS, c) - 1
    if i >= 0 and EXT[i][0] <= c < EXT[i][0] + EXT[i][1]:
        a, ln, dst, k, ty, st = EXT[i]
        return "%s@%d(%s,%s)" % (dst, (k + c - a) * CS, ty, st)
    return ""


out = open(A.out, "w", encoding="utf-8")
out.write("path\tshift\tmatch\tmoov_cluster\tmoov_offset\tmoov_size\tseconds\tchunks_lo\tlast_chunk_end\tstart_cluster\t"
          "slack\thead\tclusters\tin_use\tstart_piece\tmoov_piece\n")
seen = set()
for r in csv.DictReader(open(A.survey, encoding="utf-8"), delimiter="\t"):
    if r["start_piece"]:
        continue
    folder = r["path"].split("/")[0]
    if FS and (folder not in FS or FS[folder] != (int(r["shift_s"]), r["match"])):
        continue
    key = (r["path"], r["moov_cluster"], r["moov_offset"])
    if key in seen:
        continue
    seen.add(key)
    c, o, sz = int(r["moov_cluster"]), int(r["moov_offset"]), int(r["moov_size"])
    b = raw(coff(c) + o, sz)
    lo, hi = chunk_extents(b)
    if not hi:
        continue
    back = (hi - o + CS - 1) // CS                      # whole clusters in front of the index's cluster
    s = c - back; slack = back * CS + o - hi
    head = raw(coff(s), 12)
    iu = sum(used(x) for x in range(s, c + 1))
    out.write("\t".join(str(x) for x in (r["path"], r["shift_s"], r["match"], c, o, sz, r["seconds"], lo, hi, s, slack,
                                          head[4:12].decode("latin-1").replace("\t", " ") if head[4:8] == b"ftyp" else head.hex(),
                                          c - s + 1, iu, piece(s), piece(c))) + "\n")
out.close()
