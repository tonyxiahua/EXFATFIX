#!/usr/bin/python3
"""
zero_pieces_survey.py - read-only.  For the 0-byte MP4/MOV files that are still missing, look for videos whose index
(moov, written at the END of the file) was saved apart from the file's start, so the name/time matching could not see
them: the start piece (carved, ftyp + mdat header, no index) and the index (an orphan moov, logs/carve1/carve1.moov.tsv)
lie in different carved pieces.  One DJI clip of the rescue was such a file (rebuilt from 2 pieces).

  zero_pieces_survey.py DEVICE OUT.tsv

1. every orphan moov is read from the raw device: creation time + duration (mvhd), range of its chunk offsets;
2. a moov belongs to a missing 0-byte file when its start time (UTC) equals the file's creation time, or its end time
   equals the file's modification time, within 2 s after one whole-quarter-hour time-zone shift (|shift| <= 14 h);
3. start pieces whose mdat ends at the moov's position inside its cluster (mdat end % cluster size == moov offset in
   its cluster) and whose mdat holds every chunk of the moov are listed with the moov;
4. "direct": the carved piece holding the moov, put right after the start piece, puts the moov exactly at the mdat end.
Nothing is written except OUT.tsv.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, csv, struct, bisect, re, unicodedata, datetime, collections

DEV, OUT = sys.argv[1:3]
W = RP.WORK; LG = W + "/logs"; RR = RP.RECOVERED
boot = open(LG + "/dualwalk1/boot.bin", "rb").read(512)
BPS = 1 << boot[108]; CS = BPS << boot[109]; HEAP = struct.unpack_from("<I", boot, 88)[0] * BPS
fd = os.open(DEV, os.O_RDONLY)
csv.field_size_limit(1 << 30)


def raw(off, n):
    """n bytes at device offset off (reads whole 4 KiB blocks: the raw device needs aligned reads)"""
    a = off - off % 4096; e = off + n; e += (-e) % 4096
    return os.pread(fd, e - a, a)[off - a: off - a + n]


def coff(c):
    return HEAP + (c - 2) * CS


def boxes(b, o, e):
    while o + 8 <= e:
        sz, t = struct.unpack(">I4s", b[o:o + 8]); hs = 8
        if sz == 1:
            sz = struct.unpack(">Q", b[o + 8:o + 16])[0]; hs = 16
        if sz < hs or o + sz > e:
            return
        yield t, o, hs, sz
        o += sz


def parse_moov(b):
    r = {"chunks_lo": None, "chunks_hi": None, "tracks": []}
    def walk(o, e):
        for t, oo, hs, sz in boxes(b, o, e):
            if t in (b"trak", b"mdia", b"minf", b"stbl"):
                yield from walk(oo + hs, oo + sz)
            else:
                yield t, oo, hs, sz
    for t, oo, hs, sz in boxes(b, 8, len(b)):
        if t == b"mvhd":
            v = b[oo + hs]
            if v == 0:
                ct, mt, ts, du = struct.unpack(">IIII", b[oo + hs + 4: oo + hs + 20])
            else:
                ct, mt, ts, du = struct.unpack(">QQIQ", b[oo + hs + 4: oo + hs + 32])
            r["created"] = ct - 2082844800; r["seconds"] = du / ts if ts else 0
    lo, hi = None, None
    for t, oo, hs, sz in walk(8, len(b)):
        if t == b"hdlr":
            r["tracks"].append(b[oo + hs + 8: oo + hs + 12].decode("latin-1"))
        if t in (b"stco", b"co64"):
            n = struct.unpack(">I", b[oo + hs + 4: oo + hs + 8])[0]; w = 4 if t == b"stco" else 8
            if n:
                offs = struct.unpack(">%d%s" % (n, "I" if w == 4 else "Q"), b[oo + hs + 8: oo + hs + 8 + n * w])
                lo = min(offs) if lo is None else min(lo, min(offs)); hi = max(offs) if hi is None else max(hi, max(offs))
    r["chunks_lo"], r["chunks_hi"] = lo, hi
    return r


# --- carved pieces: physical extents -> (carved file, offset in it)
EXT = []          # (first cluster, n clusters, dst, cluster index inside the carved file)
START = []        # start pieces: ftyp + mdat header, no moov
for r in csv.DictReader(open(LG + "/carve1/carve1.manifest.tsv", encoding="utf-8", errors="surrogateescape"), delimiter="\t"):
    if not r["dst"]:
        continue
    fc, n = int(r["first_cluster"]), int(r["clusters"]); notes = r["notes"]
    m = re.search(r"stored in \d+ pieces: ([0-9+ ]+)", notes)
    pieces = [tuple(map(int, p.split("+"))) for p in m.group(1).split()] if m else [(fc, n)]
    k = 0
    for a, ln in pieces:
        EXT.append((a, ln, r["dst"], k)); k += ln
    if r["type"] == "isobmff":
        bm = re.search(r"boxes ([^;]+)", notes)
        if bm and "mdat:" in bm.group(1) and "moov:" not in bm.group(1):
            off = 0; mdat_end = None; mdat_data = None
            for part in bm.group(1).split(","):
                name, sz = part.rsplit(":", 1); sz = int(sz)
                if name == "mdat":
                    mdat_data = off + 16 if sz > 0xFFFFFFFF else off + 8; mdat_end = off + sz
                    break
                off += sz
            if mdat_end:
                START.append(dict(dst=r["dst"], first=fc, clusters=n, bytes=int(r["bytes"]), mdat_end=mdat_end,
                                  mdat_data=mdat_data, kind=r["kind"], status=r["status"]))
EXT.sort(); EXT_KEYS = [e[0] for e in EXT]


def where(c):
    """carved file and byte offset of the start of cluster c inside it"""
    i = bisect.bisect_right(EXT_KEYS, c) - 1
    if i >= 0:
        a, ln, dst, k = EXT[i]
        if a <= c < a + ln:
            return dst, (k + c - a) * CS
    return None, None


# --- the missing 0-byte videos and their times
rows = list(csv.reader(open(W + "/报告/0字节文件清单.csv", encoding="utf-8-sig")))
h = rows[0]; iR, iP = h.index("现在的结果"), h.index("文件（Expansion 上的路径）")
want = {}
for r in rows[1:]:
    cat = r[iR].split("（")[0].split("：")[0].split("；")[0]
    if cat in ("没找到", "没放", "只找到一部分，没放") and os.path.splitext(r[iP])[1].lower() in (".mp4", ".mov"):
        want[unicodedata.normalize("NFC", r[iP])] = cat
T = []
with open(LG + "/copy_main.manifest.tsv", encoding="utf-8", errors="surrogateescape") as f:
    hh = f.readline().rstrip("\n").split("\t"); iRel, iM, iB = hh.index("relpath"), hh.index("mtime"), hh.index("birthtime")
    for line in f:
        p = line.rstrip("\n").split("\t"); k = unicodedata.normalize("NFC", p[iRel])
        if k in want:
            T.append(dict(path=p[iRel], cat=want[k], mtime=int(p[iM]), birth=int(p[iB])))
print("missing 0-byte videos:", len(T), " start pieces:", len(START), flush=True)


def fits(t, x):
    """x - t is a whole number of quarter hours (|shift| <= 14 h) give or take 2 s -> the shift, else None"""
    d = x - t; q = round(d / 900.0)
    return q * 900 if abs(q) <= 56 and abs(d - q * 900) <= 2 else None


moovs = sorted({(int(r["cluster"]), int(r["offset"]), int(r["moov_size"]))
                for r in csv.DictReader(open(LG + "/carve1/carve1.moov.tsv"), delimiter="\t")})
print("orphan moovs:", len(moovs), flush=True)
out = open(OUT, "w", encoding="utf-8")
out.write("path\tcat\tmoov_cluster\tmoov_offset\tmoov_size\tcreated_utc\tseconds\tmatch\tshift_s\ttracks\tchunks_hi\t"
          "moov_piece\tmoov_piece_off\tstart_piece\tstart_bytes\tmdat_end\tdirect\tgap_bytes\tnote\n")
by_path = collections.defaultdict(list)
for c, o, sz in moovs:
    try:
        head = raw(coff(c) + o, min(sz, 4096))      # mvhd comes first: read the whole index only for a time match
        if head[4:8] != b"moov":
            continue
        mv = parse_moov(head)
    except (OSError, struct.error, IndexError, ValueError):
        continue
    if "created" not in mv:
        continue
    hits = [t for t in T if fits(t["birth"], mv["created"]) is not None
            or fits(t["mtime"], mv["created"] + mv["seconds"]) is not None]
    if not hits:
        continue
    try:
        mv = parse_moov(raw(coff(c) + o, sz))
    except (OSError, struct.error, IndexError, ValueError):
        pass
    for t in hits:
        s1 = fits(t["birth"], mv["created"]); s2 = fits(t["mtime"], mv["created"] + mv["seconds"])
        if s1 is None and s2 is None:
            continue
        match = "start" if s1 is not None else "end"; shift = s1 if s1 is not None else s2
        mp, mpo = where(c)
        cands = [s for s in START if s["mdat_end"] % CS == o and (mv["chunks_hi"] or 0) < s["mdat_end"]
                 and (mv["chunks_lo"] or s["mdat_data"]) >= s["mdat_data"]]
        if not cands:
            cands = [None]
        for s in cands:
            direct = gap = ""; note = ""
            if s and mp:
                piece_start_in_file = s["mdat_end"] - (mpo + o)      # where the moov's piece would begin in the file
                gap = piece_start_in_file - s["clusters"] * CS
                direct = "yes" if gap == 0 and mp != s["dst"] else "no"
            if not mp:
                note = "moov not inside any carved piece"
            out.write("\t".join(str(x) for x in (
                t["path"], t["cat"], c, o, sz, datetime.datetime.utcfromtimestamp(mv["created"]).strftime("%Y-%m-%d %H:%M:%S"),
                "%.3f" % mv["seconds"], match, shift, ",".join(mv["tracks"]), mv["chunks_hi"], mp or "", mpo if mp else "",
                s["dst"] if s else "", s["bytes"] if s else "", s["mdat_end"] if s else "", direct, gap, note)) + "\n")
            by_path[t["path"]].append(direct)
out.close()
print("missing videos with an index found:", len(by_path))
print("  with a start piece put right in front of it (direct):", sum(1 for v in by_path.values() if "yes" in v))
print("  with a start piece but a gap:", sum(1 for v in by_path.values() if "yes" not in v and "no" in v))
print("  index only:", sum(1 for v in by_path.values() if all(x == "" for x in v)))
