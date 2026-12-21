#!/usr/bin/python3
"""
sample_check.py - look at every sample of an MP4/MOV through its own index (moov) and say which byte ranges of the
file do not hold what the index says (foreign data left by interleaved writes).  Reads only, front to back.

  sample_check.py FILE [--ranges N]

video (hvc1/hev1/avc1/avc3): the NAL units of each sample must run exactly to the sample end, with valid NAL headers
audio (mp4a):                first byte of each AAC frame (histogram; frames whose element id is not SCE/CPE/LFE/fill
                             are counted as bad)
DJI djmd:                    the protobuf of each frame must parse and carry the clock (field 3.1.2, microseconds)
Bad samples are merged into byte ranges of the file (prints the first N ranges per track).
"""
import os, sys, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

path = sys.argv[1]
NR = int(sys.argv[sys.argv.index("--ranges") + 1]) if "--ranges" in sys.argv else 40
size = os.path.getsize(path)
moov, mpos = mp4lib.read_moov(path)
if moov is None:
    sys.exit("no moov")
trs = mp4lib.tracks(moov)
f = open(path, "rb", buffering=32 << 20)


def varint(b, p):
    v = 0; s = 0
    while True:
        if p >= len(b) or s > 63:
            raise ValueError("varint")
        c = b[p]; p += 1; v |= (c & 0x7F) << s; s += 7
        if c < 0x80:
            return v, p


def pb_fields(b):
    p = 0; out = []
    while p < len(b):
        key, p = varint(b, p); fn, wt = key >> 3, key & 7
        if fn == 0:
            raise ValueError("field 0")
        if wt == 0:
            v, p = varint(b, p)
        elif wt == 1:
            v = b[p:p + 8]; p += 8
        elif wt == 5:
            v = b[p:p + 4]; p += 4
        elif wt == 2:
            n, p = varint(b, p)
            if p + n > len(b):
                raise ValueError("length")
            v = b[p:p + n]; p += n
        else:
            raise ValueError("wire type %d" % wt)
        out.append((fn, wt, v))
    return out


def djmd_clock(b):
    for fn, wt, v in pb_fields(b):
        if fn == 3 and wt == 2:
            for fn2, wt2, v2 in pb_fields(v):
                if fn2 == 1 and wt2 == 2:
                    for fn3, wt3, v3 in pb_fields(v2):
                        if fn3 == 2 and wt3 == 0:
                            return v3
    return None


def nal_ok(b, hevc, lsize=4):
    p = 0; end = len(b); cnt = 0
    while p < end:
        if p + lsize + 2 > end:
            return False
        ln = int.from_bytes(b[p:p + lsize], "big")
        if ln < 2 or p + lsize + ln > end:
            return False
        b0, b1 = b[p + lsize], b[p + lsize + 1]
        if b0 & 0x80:
            return False
        if hevc and ((b0 & 1) or (b1 >> 3) or (b1 & 7) == 0):
            return False
        p += lsize + ln; cnt += 1
    return cnt > 0


st = [dict(type=t.handler, fourcc=t.fourcc, samples=0, bad=0, spans=[], hist=collections.Counter(), clocks=[])
      for t in trs]
for off, ti, si, n, nb in mp4lib.file_chunks(trs):
    t = trs[ti]; s = st[ti]; kind = t.fourcc
    if off + nb > size:
        data = b""
    else:
        f.seek(off); data = f.read(nb)
    p = 0
    for k in range(n):
        ss = t.bytes_per_frame if (t.const_size == 1 and t.bytes_per_frame) else t.sample_size(si + k)
        b = data[p:p + ss]; ok = len(b) == ss
        if ok:
            if kind in ("hvc1", "hev1", "avc1", "avc3"):
                ok = nal_ok(b, kind.startswith("hv"))
            elif kind in ("apch", "apcn", "apcs", "apco", "ap4h", "ap4x"):       # ProRes: frame size + 'icpf'
                ok = len(b) >= 8 and b[4:8] == b"icpf" and int.from_bytes(b[:4], "big") <= len(b)
            elif kind == "mp4a" and ss:
                s["hist"][b[0]] += 1; ok = (b[0] >> 5) in (0, 1, 3, 6)
            elif kind == "djmd":
                try:
                    c = djmd_clock(b); ok = c is not None
                    if ok:
                        s["clocks"].append((off + p, c))
                except ValueError:
                    ok = False
        s["samples"] += 1
        if not ok:
            s["bad"] += 1; a = off + p
            if s["spans"] and s["spans"][-1][1] >= a - (8 << 20):
                s["spans"][-1][1] = a + ss; s["spans"][-1][2] += 1
            else:
                s["spans"].append([a, a + ss, 1])
        p += ss

report = {"file": path, "size": size, "moov_at": mpos, "tracks": []}
for ti, s in enumerate(st):
    tr = {"track": ti, "type": s["type"], "fourcc": s["fourcc"], "samples": s["samples"], "bad": s["bad"],
          "bad_spans": s["spans"][:NR]}
    if s["hist"]:
        tr["first_bytes"] = {"%02x" % k: v for k, v in s["hist"].most_common(6)}
    cl = s["clocks"]
    if cl:
        tr["clock_first_last"] = [cl[0][1], cl[-1][1]]
        tr["clock_jumps"] = [[p1, c0, c1] for (p0, c0), (p1, c1) in zip(cl, cl[1:]) if not (0 < c1 - c0 < 200000)][:NR]
    report["tracks"].append(tr)
print(json.dumps(report))
