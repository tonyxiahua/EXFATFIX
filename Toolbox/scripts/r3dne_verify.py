#!/usr/bin/python3
"""
r3dne_verify.py - check that a RED R3D NE file (Nikon; an NR3D video track in ISO-BMFF) holds the frames of ONE clip,
in order.  Read-only.

  r3dne_verify.py OUT.jsonl FILE... [--full]

Per frame: the frame header (an NRAW box of exactly the frame size with NRFM and NRFH) and the frame counter (byte 770
of NRFH: hi | (u XOR mask) with u = (frame + u0) mod 63; hi (top two bits: 0x40, or 0x80 in some clips), mask
and u0 belong to the clip and are learnt from its first 200 frames).  A frame of another clip recorded with the same settings has the same layout and passes every
structure check, but its counter is off by a constant d (that clip's u0 minus ours): the output lists the stretches
of frames by d (d = 0: this clip).
--full also checks, in every frame, each slice header (JPEG XS SLH, FF20 0004 + slice number, at the places the first
frames show) and the end mark FF11 (reads the whole file).
Files without an NR3D track are reported as such and skipped.
"""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

OUT = sys.argv[1]
FULL = "--full" in sys.argv
FILES = [a for a in sys.argv[2:] if a != "--full"]
SLH = b"\xff\x20\x00\x04"
LEARN = 200                                       # frames at the start the counter is learnt from


def counter_byte(fn, mask, u0, hi=0x40):
    """the frame counter byte of frame fn: hi | (u XOR mask), u = (fn + u0) mod 63 (hi, mask and u0 per clip; hi,
    the top two bits, is 0x40 in most clips and 0x80 in others)"""
    return hi | (((fn + u0) % 63) ^ mask)


def learn_counter(pairs):
    his = {b & 0xc0 for fn, b in pairs}
    if len(his) != 1:
        return None
    hi = his.pop()
    fits = [(mk, u0) for mk in range(64) for u0 in range(63)
            if all(b == counter_byte(fn, mk, u0, hi) for fn, b in pairs)]
    if not fits or len({tuple(counter_byte(fn, mk, u0, hi) for fn in range(126)) for mk, u0 in fits}) != 1:
        return None
    return fits[0] + (hi,)


def head_ok(b, ss):
    return (len(b) >= 28 and int.from_bytes(b[:4], "big") == ss and b[4:8] == b"NRAW"
            and b[8:16] == b"\x00\x00\x00\x0cNRFM" and b[24:28] == b"NRFH")


def slice_places(b):
    p = []; x = -1                               # slice k's header is the first FF20 0004 + k after slice k-1's
    while True:
        x = b.find(SLH + len(p).to_bytes(2, "big"), x + 1)
        if x < 0:
            break
        p.append(x)
    return p if len(p) >= 2 else None


for path in FILES:
    t0 = time.time(); row = dict(path=path, checked_at=time.strftime("%Y-%m-%d %H:%M:%S"))
    try:
        st = os.stat(path); row.update(size=st.st_size, mtime=int(st.st_mtime))   # the record holds for this file only
        moov, mpos = mp4lib.read_moov(path)
        trs = mp4lib.tracks(moov)
        vt = [t for t in trs if t.fourcc == "NR3D"]
        if len(vt) != 1:
            row["result"] = "not R3D NE"; raise StopIteration
        v = vt[0]; size = os.path.getsize(path)
        offs = []
        for off, ti, si, n, nb in mp4lib.file_chunks(trs):
            if trs[ti] is v:
                p = off
                for q in range(n):
                    ss = v.sample_size(si + q); offs.append((si + q, p, ss)); p += ss
        offs.sort()
        fps = v.timescale / v.stts[0][1] if v.stts else 0
        bad_head = []; beyond = 0; segs = []; tmpl = None; bad_marks = []
        with open(path, "rb") as f:
            pairs = []
            for fn, off, ss in offs[:LEARN]:
                if off + ss <= size:
                    f.seek(off + 790); pairs.append((fn, f.read(1)[0]))
            fit = learn_counter(pairs)
            if fit is None:
                row["result"] = "counter not learnable from the first %d frames" % len(pairs); raise StopIteration
            mask, u0, hi = fit; n0 = dict(mask=mask, u0=u0, hi=hi)
            for fn, off, ss in offs:
                if off + ss > size:
                    beyond += 1; continue
                f.seek(off)
                b = f.read(ss if FULL else 800)
                if not head_ok(b, ss):
                    bad_head.append(fn); d = None
                else:
                    c = b[20 + 770]; u = (c & 0x3f) ^ mask
                    d = None if (c & 0xc0) != hi or u == 63 else (u - fn - u0) % 63
                if FULL and d is not None:
                    if tmpl is None:
                        tmpl = slice_places(b)
                    ok = tmpl is not None and all(b[x:x + 6] == SLH + k.to_bytes(2, "big") for k, x in enumerate(tmpl)) \
                        and b[ss - 2:ss] == b"\xff\x11"
                    if not ok:
                        bad_marks.append(fn)
                if segs and segs[-1][2] == d and segs[-1][1] == fn - 1:
                    segs[-1][1] = fn
                else:
                    segs.append([fn, fn, d])
        other = sum(s[1] - s[0] + 1 for s in segs if s[2] != 0)
        row.update(frames=len(offs), frames_beyond_file_end=beyond, fps=round(fps, 3), n0=n0,
                   frames_bad_header=len(bad_head), first_bad_headers=bad_head[:10],
                   frames_not_this_clip=other,
                   stretches=[dict(first=s[0], last=s[1], d=s[2], from_second=round(s[0] / fps, 2) if fps else None,
                                   to_second=round((s[1] + 1) / fps, 2) if fps else None) for s in segs][:200])
        if FULL:
            row.update(slices=len(tmpl) if tmpl else None, frames_bad_slices=len(bad_marks), first_bad_slices=bad_marks[:20])
        row["result"] = "one clip" if other == 0 and not bad_head and not (FULL and bad_marks) else "MIXED OR DAMAGED"
    except StopIteration:
        pass
    except Exception as e:
        row.update(result="error", why=repr(e))
    row["took_s"] = round(time.time() - t0, 1)
    with open(OUT, "a", encoding="utf-8", errors="surrogateescape") as o:
        o.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in row.items() if k != "stretches"}, ensure_ascii=False), flush=True)
    if row.get("stretches") and len(row["stretches"]) > 1:
        for s in row["stretches"][:12]:
            print("   ", s, flush=True)
