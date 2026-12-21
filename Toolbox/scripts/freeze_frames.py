#!/usr/bin/python3
"""
freeze_frames.py - make a copy of a QuickTime/MP4 file in which every damaged picture frame shows the last good
frame before it (a freeze), instead of broken picture.

The damaged bytes are known by file cluster: clusters whose data was lost (their place on the disk was reused) and
that gap_fill.py wrote as zeros.  Only the moov changes: the picture track gets one sample per chunk, and each
damaged sample points at the bytes of the last good frame before it.  The media data is copied unchanged, so the
sound in a lost cluster stays zeros (silence).  Needs an all-intra picture track (every frame a sync sample), so a
frame shown twice does not change any other frame.  Never writes to SRC.

  freeze_frames.py SRC OUT (--gap-log GAP_FILL.jsonl --rel REL | --lost-clusters 1,2,3) [--cluster-size 262144]
                   [--expect N] [--log LOG.jsonl] [--apply]

Without --apply only the plan is printed (which frames, from which good frame).  With --apply OUT is written
(refused if it exists) and one JSON line is appended to LOG.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, struct, argparse, hashlib, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("out")
ap.add_argument("--gap-log"); ap.add_argument("--rel")
ap.add_argument("--lost-clusters")
ap.add_argument("--cluster-size", type=int, default=262144)
ap.add_argument("--expect", type=int)
ap.add_argument("--log")
ap.add_argument("--apply", action="store_true")
A = ap.parse_args()
for p in (A.out, A.log or ""):
    rp = os.path.realpath(p) if p else ""
    if RP.on_source(rp):
        sys.exit("refusing: %s is on the source volume" % p)

if A.lost_clusters:
    lost = sorted(int(x) for x in A.lost_clusters.split(",") if x.strip())
elif A.gap_log and A.rel:
    lost = None
    for line in open(A.gap_log, encoding="utf-8"):
        line = line.strip()
        if not line.startswith("{"):
            continue
        r = json.loads(line)
        if r.get("path") == A.rel and r.get("lost_file_clusters") is not None:
            if r.get("lost_clusters", 0) > len(r["lost_file_clusters"]):
                sys.exit("the log lists only %d of %d lost clusters" % (len(r["lost_file_clusters"]), r["lost_clusters"]))
            lost = sorted(r["lost_file_clusters"])
    if lost is None:
        sys.exit("no lost clusters for %s in %s" % (A.rel, A.gap_log))
else:
    sys.exit("give --lost-clusters or --gap-log and --rel")
CS = A.cluster_size
ranges = [(k * CS, (k + 1) * CS) for k in lost]

boxes = list(mp4lib.top_level(A.src))
size = os.path.getsize(A.src)
moov, mpos = mp4lib.read_moov(A.src)
if moov is None:
    sys.exit("no moov")
mb = [b for b in boxes if b[0] == b"moov"][0]
if mpos + mb[3] != size:
    sys.exit("moov is not the last box (moov at %d, %d bytes; file %d bytes)" % (mpos, mb[3], size))
dat = [b for b in boxes if b[0] == b"mdat"]
if len(dat) != 1 or dat[0][1] + dat[0][3] != mpos:
    sys.exit("expected one mdat right before the moov: %r" % boxes)
mdat_s, mdat_e = dat[0][1] + dat[0][2], dat[0][1] + dat[0][3]
for a, b in ranges:
    if a < mdat_s or b > mdat_e:
        sys.exit("lost cluster range %d-%d is not inside the mdat" % (a, b))

# the lost clusters must really be zeros in SRC (that is how gap_fill.py writes them)
with open(A.src, "rb") as f:
    for a, b in ranges:
        f.seek(a); d = f.read(b - a)
        if d.count(0) != len(d):
            sys.exit("cluster at byte %d is not all zeros in SRC" % a)

trs = mp4lib.tracks(moov)
vt = [i for i, t in enumerate(trs) if t.handler == "vide"]
if len(vt) != 1:
    sys.exit("expected one picture track, found %d" % len(vt))
vi = vt[0]; V = trs[vi]
n = V.nsamples
if V.stss is not None and len(V.stss) != n:
    sys.exit("picture track is not all-intra (%d sync samples of %d)" % (len(V.stss), n))
if V.stsd_entries != 1:
    sys.exit("more than one sample description")
offs = []; sizes = []
for off, si, cnt, b in V.chunks():
    p = off
    for k in range(si, si + cnt):
        s = V.sample_size(k); offs.append(p); sizes.append(s); p += s
assert len(offs) == n


def hit(o, s):
    return any(o < b and o + s > a for a, b in ranges)


damaged = [i for i in range(n) if hit(offs[i], sizes[i])]
if A.expect is not None and len(damaged) != A.expect:
    sys.exit("found %d damaged frames, expected %d" % (len(damaged), A.expect))
dset = set(damaged); src_of = {}
last = None
for i in range(n):
    if i in dset:
        if last is None:
            sys.exit("frame %d is damaged and there is no good frame before it" % i)
        src_of[i] = last
    else:
        last = i
# the same for every frame of the sound track: how many seconds of it lie in the lost clusters (zeros = silence)
silent = []
for t in trs:
    if t.handler != "soun":
        continue
    bpf = t.bytes_per_frame or 0
    for off, si, cnt, b in t.chunks():
        for a, e in ranges:
            lo, hi = max(a, off), min(e, off + b)
            if lo < hi and bpf:
                silent.append(((si + (lo - off) // bpf) / t.timescale, (si + (hi - off) // bpf) / t.timescale))
dur = [d for c, d in V.stts for _ in range(c)]
t0 = []; acc = 0
for d in dur:
    t0.append(acc); acc += d
runs = []
for i in damaged:
    if runs and runs[-1][1] == i - 1 and src_of[runs[-1][0]] == src_of[i]:
        runs[-1][1] = i
    else:
        runs.append([i, i])
plan = [{"frames": [a, b], "seconds": [round(t0[a] / V.timescale, 3), round((t0[b] + dur[b]) / V.timescale, 3)],
         "shows_frame": src_of[a]} for a, b in runs]
print(json.dumps({"src": A.src, "frames": n, "fps": round(V.timescale / dur[0], 3) if dur else None,
                  "lost_clusters": len(lost), "damaged_frames": len(damaged), "freeze": plan,
                  "silent_seconds": [[round(a, 3), round(b, 3)] for a, b in silent][:5],
                  "silent_total_s": round(sum(b - a for a, b in silent), 3)}, ensure_ascii=False))


# ---- new moov: the picture track's stbl gets stsc (1 sample per chunk), stsz and stco/co64 per sample ----
def box(typ, body):
    return struct.pack(">I", 8 + len(body)) + typ + body


new_offs = [offs[src_of.get(i, i)] for i in range(n)]
new_sizes = [sizes[src_of.get(i, i)] for i in range(n)]
sdi = V.stsc[0][2]
stsc = box(b"stsc", struct.pack(">II", 0, 1) + struct.pack(">III", 1, 1, sdi))
stsz = box(b"stsz", struct.pack(">III", 0, 0, n) + struct.pack(">%dI" % n, *new_sizes))
if max(new_offs) < 1 << 32 and not V.co64:
    stco = box(b"stco", struct.pack(">II", 0, n) + struct.pack(">%dI" % n, *new_offs))
else:
    stco = box(b"co64", struct.pack(">II", 0, n) + struct.pack(">%dQ" % n, *new_offs))
CONTAINERS = (b"moov", b"trak", b"mdia", b"minf", b"stbl")


def rebuild(buf, pos, hs, sz, path):
    """the box at pos with its children rebuilt; in the picture track's stbl the three tables are replaced"""
    typ = buf[pos + 4:pos + 8]
    if typ not in CONTAINERS:
        return buf[pos:pos + sz]
    if hs != 8:
        raise SystemExit("unexpected 64-bit size on %r" % typ)
    out = []
    ti = -1
    for ctyp, cpos, chs, csz in mp4lib.iter_boxes(buf, pos + hs, pos + sz):
        if typ == b"moov" and ctyp == b"trak":
            ti = rebuild.trak; rebuild.trak += 1
            out.append(rebuild(buf, cpos, chs, csz, path + [(ctyp, ti)]))
        elif typ == b"stbl" and any(t == b"trak" and k == vi for t, k in path):
            if ctyp == b"stsc":
                out.append(stsc)
            elif ctyp == b"stsz":
                out.append(stsz)
            elif ctyp in (b"stco", b"co64"):
                out.append(stco)
            elif ctyp == b"stz2":
                out.append(stsz)
            else:
                out.append(buf[cpos:cpos + csz])
        else:
            out.append(rebuild(buf, cpos, chs, csz, path + [(ctyp, None)]))
    body = b"".join(out)
    return struct.pack(">I", 8 + len(body)) + typ + body


rebuild.trak = 0
new_moov = rebuild(moov, 0, 8, len(moov), [])
# check: read the new moov back and compare every sample of every track
chk = mp4lib.tracks(new_moov)
assert len(chk) == len(trs)
for i, (t0_, t1_) in enumerate(zip(trs, chk)):
    if i == vi:
        o2 = []
        for off, si, c, b in t1_.chunks():
            p = off
            for k in range(si, si + c):
                o2.append((p, t1_.sample_size(k))); p += t1_.sample_size(k)
        assert o2 == list(zip(new_offs, new_sizes)), "picture table check failed"
        assert t1_.stts == t0_.stts and t1_.stss == t0_.stss
    else:
        assert t1_.chunks() == t0_.chunks() and t1_.stts == t0_.stts, "track %d changed" % i
print("new moov %d bytes (was %d); tables checked" % (len(new_moov), len(moov)))
if not A.apply:
    sys.exit(0)
if os.path.lexists(A.out):
    sys.exit("refusing: %s exists" % A.out)
os.makedirs(os.path.dirname(os.path.abspath(A.out)), exist_ok=True)
t_start = time.time()
h = hashlib.sha256()
tmp = A.out + ".part"
with open(A.src, "rb") as f, open(tmp, "xb") as g:
    left = mpos
    while left:
        d = f.read(min(16 << 20, left))
        if not d:
            sys.exit("SRC shorter than expected")
        g.write(d); h.update(d); left -= len(d)
    g.write(new_moov); h.update(new_moov)
    g.flush(); os.fsync(g.fileno())
st = os.stat(A.src)
os.utime(tmp, (st.st_atime, st.st_mtime))
os.rename(tmp, A.out)
row = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "src": A.src, "out": A.out, "out_bytes": os.path.getsize(A.out),
       "sha256": h.hexdigest(), "frames": n, "damaged_frames": damaged, "freeze": plan,
       "silent_seconds": [[round(a, 3), round(b, 3)] for a, b in silent], "took_s": round(time.time() - t_start, 1)}
if A.log:
    with open(A.log, "a", encoding="utf-8") as lg:
        lg.write(json.dumps(row, ensure_ascii=False) + "\n")
print(json.dumps({k: v for k, v in row.items() if k != "damaged_frames"}, ensure_ascii=False))
