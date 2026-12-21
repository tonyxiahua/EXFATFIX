#!/usr/bin/python3
"""
tail_probe.py - for a cut file whose index (moov) is in the part that survived: which clusters of the source disk hold
the missing rest?  Every missing cluster of the file is tested against the index: where a video frame starts inside
it, the bytes there must be the frame's own NAL units (lengths that run exactly to the frame end, valid headers);
ProRes frames must start with their size and 'icpf'.  Read-only (raw device).

  tail_probe.py DEVICE DUALWALK_DIR MIRROR_FILE FIRST_CLUSTER NOFAT(0/1) LIVE_BYTES FILE_BYTES OUT.json
                [--scan N]      search N clusters before and after the end of the surviving part (default 65536)

Result: a list of extents  (file cluster j .. j+n-1  <-  disk cluster c .. c+n-1)  with how many frame starts each one
proved, and the file clusters still missing.
"""
import os, sys, struct, mmap, json, bisect, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

ap = argparse.ArgumentParser()
for x in ("device", "dualwalk", "mirror", "first", "nofat", "live", "size", "out"):
    ap.add_argument(x)
ap.add_argument("--scan", type=int, default=65536)
A = ap.parse_args()
fd = os.open(A.device, os.O_RDONLY)
boot = os.pread(fd, 4096, 0)
bps = 1 << boot[108]; CS = bps << boot[109]
heap = struct.unpack_from("<I", boot, 88)[0] * bps
ff = open(os.path.join(A.dualwalk, "fat.bin"), "rb")
FAT = memoryview(mmap.mmap(ff.fileno(), 0, access=mmap.ACCESS_READ)).cast("I")
bf = open(os.path.join(A.dualwalk, "bitmap.bin"), "rb")
BM = mmap.mmap(bf.fileno(), 0, access=mmap.ACCESS_READ)
NF = len(FAT)
first = int(A.first); nofat = A.nofat == "1"; live = int(A.live); size = int(A.size)


def allocated(c):
    i = c - 2
    return (BM[i >> 3] >> (i & 7)) & 1


def rd(c):
    return os.pread(fd, CS, heap + (c - 2) * CS)


# the surviving clusters of the file
need_live = -(-live // CS)
runs = []
if nofat:
    runs = [(first, need_live)]
else:
    c = first; runs = [[first, 1]]; seen = 1
    while seen < need_live:
        nx = FAT[c]
        if nx >= 0xFFFFFFF8 or nx < 2 or nx >= NF:
            break
        if nx == runs[-1][0] + runs[-1][1]:
            runs[-1][1] += 1
        else:
            runs.append([nx, 1])
        c = nx; seen += 1
last_c = runs[-1][0] + runs[-1][1] - 1
# the file's layout from its own index
moov, mpos = mp4lib.read_moov(A.mirror)
trs = mp4lib.tracks(moov)
starts = []          # (file offset, sample size, kind)
for off, ti, si, n, nb in mp4lib.file_chunks(trs):
    t = trs[ti]; p = off
    for k in range(n):
        ss = t.bytes_per_frame if (t.const_size == 1 and t.bytes_per_frame) else t.sample_size(si + k)
        if p + ss > live - CS:
            kind = t.fourcc if t.fourcc in ("hvc1", "hev1", "avc1", "avc3", "apch", "apcn", "apcs", "apco", "ap4h", "ap4x") else None
            if kind:
                starts.append((p, ss, kind))
        p += ss
starts.sort()
offs = [s[0] for s in starts]


def nal_ok_partial(b, p, end, hevc):
    """NAL units from p must chain up to end (or run past the end of the buffer); returns (ok, complete)"""
    while p < end:
        if p + 6 > len(b):
            return True, False
        ln = int.from_bytes(b[p:p + 4], "big")
        if ln < 2 or p + 4 + ln > end:
            return False, False
        b0, b1 = b[p + 4], b[p + 5]
        if b0 & 0x80 or (hevc and ((b0 & 1) or (b1 >> 3) or (b1 & 7) == 0)):
            return False, False
        p += 4 + ln
    return p == end, True


def test(j, data):
    """does disk data fit file cluster j?  -> (proved, failed)"""
    lo, hi = j * CS, (j + 1) * CS
    i = bisect.bisect_left(offs, lo); ok = bad = 0
    while i < len(starts) and starts[i][0] < hi:
        off, ss, kind = starts[i]; rel = off - lo
        if kind.startswith("ap"):
            if rel + 8 <= CS:
                good = data[rel + 4:rel + 8] == b"icpf" and int.from_bytes(data[rel:rel + 4], "big") <= ss
                ok += good; bad += not good
        else:
            g, _ = nal_ok_partial(data, rel, rel + ss, kind.startswith("hv"))
            ok += g; bad += not g
        i += 1
    return ok, bad


jfirst = need_live if live % CS == 0 else need_live - 1
stream_j = sum(n for _, n in runs)
jlast = -(-size // CS) - 1
missing = list(range(stream_j, jlast + 1))
print("file clusters: %d, surviving %d (last disk cluster %d), missing %d (j %d..%d), frame starts in the missing part %d"
      % (jlast + 1, stream_j, last_c, len(missing), stream_j, jlast,
         sum(1 for s in starts if s[0] >= stream_j * CS)), flush=True)
# 1. right behind the surviving part (the driver may have written on without linking the FAT)
extents = []
j = stream_j; c = last_c + 1


def follow(j, c):
    n = 0; proved = 0
    while j <= jlast:
        data = rd(c)
        ok, bad = test(j, data)
        if bad:
            break
        proved += ok; n += 1; j += 1; c += 1
    return n, proved


n, proved = follow(j, c)
if n:
    extents.append(dict(j=j, c=c, n=n, proved=proved, how="right behind"))
    j += n
# 2. search around for the next extents
scan_lo = max(2, last_c - A.scan); scan_hi = min(NF - 1, last_c + A.scan)
while j <= jlast:
    found = None
    i0 = bisect.bisect_left(offs, j * CS)
    if not (i0 < len(offs) and offs[i0] < (j + 1) * CS):     # only a cluster with a frame start can be recognised
        print("file cluster %d has no frame start; cannot be searched alone" % j, flush=True)
        break
    for c in range(scan_lo, scan_hi + 1):
        if allocated(c):              # data still missing can only be in clusters that are free now
            continue
        data = rd(c)
        ok, bad = test(j, data)
        if ok and not bad:
            found = c; break
    if found is None:
        print("file cluster %d: not found within %d clusters" % (j, A.scan), flush=True)
        break
    n, proved = follow(j, found)
    extents.append(dict(j=j, c=found, n=n, proved=proved, how="search"))
    j += n
res = dict(file=A.mirror, live=live, size=size, surviving_runs=runs, extents=extents,
           missing_after=list(range(j, jlast + 1))[:5] + (["..."] if jlast - j > 5 else []), complete=j > jlast)
json.dump(res, open(A.out, "w"), indent=1)
print(json.dumps(dict(extents=extents, complete=res["complete"], next_missing_j=j if j <= jlast else None)))
