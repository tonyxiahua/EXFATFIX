#!/usr/bin/python3
"""
avc_rebuild.py - give a cut QuickTime movie with H.264 picture (with B-frames), PCM sound and a timecode track a new
index (moov), so the part that is there plays.  For movies written by Apple's exporter (AVFoundation/VideoToolbox):
chunks are written back to back, the timecode sample first, then sound and picture in turns.  Reads the broken file
and a healthy reference movie from the same exporter settings; writes OUT only.

  avc_rebuild.py REFERENCE BROKEN OUT [--dry] [--allow N]

  1. learns from the reference: the SPS (from avcC), frames per picture chunk, sound frames per chunk and their size;
  2. self-test: scans the reference's own data the same way (as many bytes as the broken file has) and must find
     exactly the frames (place, size, key frame), the display order (ctts) and the sound chunks its index lists;
  3. scans the broken file.  A frame is one slice NAL unit (SEI units in front belong to it); the display order of
     every frame comes from its pic_order_cnt in the slice header.  At the end only frames whose display order has no
     hole are kept (a B-frame whose neighbours are cut off is left out), and only whole sound chunks;
  4. writes BROKEN's bytes unchanged (only the mdat size is set to the bytes that are there) and a new moov made from
     the reference's (its own notes (udta/meta) left out).
Prints one JSON line.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, struct, time, math
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib, rebuild_index as RB


class Fail(Exception):
    pass


class Bits:
    def __init__(self, b):
        # remove emulation prevention bytes (00 00 03)
        out = bytearray(); z = 0
        for x in b:
            if z >= 2 and x == 3:
                z = 0; continue
            out.append(x); z = z + 1 if x == 0 else 0
        self.b = bytes(out); self.p = 0

    def u(self, n):
        v = 0
        for _ in range(n):
            if self.p >= 8 * len(self.b):
                raise Fail("bitstream too short")
            v = (v << 1) | ((self.b[self.p >> 3] >> (7 - (self.p & 7))) & 1); self.p += 1
        return v

    def ue(self):
        z = 0
        while self.u(1) == 0:
            z += 1
            if z > 31:
                raise Fail("bad exp-golomb")
        return (1 << z) - 1 + self.u(z)

    def se(self):
        k = self.ue()
        return (k + 1) // 2 if k & 1 else -(k // 2)


def parse_sps(nal):
    r = Bits(nal[1:])
    prof = r.u(8); r.u(8); r.u(8); r.ue()
    sps = {"profile": prof, "chroma": 1}
    if prof in (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135):
        sps["chroma"] = r.ue()
        if sps["chroma"] == 3:
            sps["sep"] = r.u(1)
        r.ue(); r.ue(); r.u(1)
        if r.u(1):
            raise Fail("SPS with scaling matrix not supported")
    sps["log2_fn"] = r.ue() + 4
    sps["poc_type"] = r.ue()
    if sps["poc_type"] == 0:
        sps["log2_poc"] = r.ue() + 4
    else:
        raise Fail("pic_order_cnt_type %d not supported" % sps["poc_type"])
    r.ue(); r.u(1)
    r.ue(); r.ue()
    sps["frame_mbs_only"] = r.u(1)
    if not sps["frame_mbs_only"]:
        raise Fail("interlaced (field) coding not supported")
    return sps


def slice_info(sps, nal):
    """(first_mb, slice_type, pps_id, frame_num, idr, poc_lsb, nal_ref_idc) from a slice NAL unit"""
    t = nal[0] & 31; ref = (nal[0] >> 5) & 3
    r = Bits(nal[1:24])
    first = r.ue(); st = r.ue(); pps = r.ue()
    fn = r.u(sps["log2_fn"])
    if t == 5:
        r.ue()
    lsb = r.u(sps["log2_poc"])
    return first, st % 5, pps, fn, t == 5, lsb, ref


class Src:
    W = 16 << 20

    def __init__(self, path):
        self.f = open(path, "rb"); self.size = os.fstat(self.f.fileno()).st_size; self.base = -1; self.buf = b""

    def get(self, pos, n):
        if pos < 0 or pos >= self.size:
            return b""
        if not (self.base <= pos and pos + n <= self.base + len(self.buf)):
            if n > self.W:
                self.f.seek(pos); return self.f.read(n)
            self.base = pos - pos % 4096; self.f.seek(self.base); self.buf = self.f.read(self.W)
        return self.buf[pos - self.base:pos - self.base + n]


class Profile:
    def __init__(self, path):
        moov, _ = mp4lib.read_moov(path)
        if moov is None:
            raise Fail("reference has no moov")
        self.path = path; self.moov = moov; self.own = False
        trs = self.trs = mp4lib.tracks(moov)
        mv = mp4lib.find(moov, 8, len(moov), [b"mvhd"]); b = mv[0] + mv[1]
        self.movie_ts = mp4lib.u32(moov, b + (20 if moov[b] == 1 else 12))
        vids = [i for i, t in enumerate(trs) if t.handler == "vide"]
        auds = [i for i, t in enumerate(trs) if t.handler == "soun"]
        tcs = [i for i, t in enumerate(trs) if t.fourcc == "tmcd"]
        if len(vids) != 1 or len(auds) != 1 or len(tcs) != 1 or len(trs) != 3:
            raise Fail("reference tracks not understood: %s" % [(t.fourcc, t.handler) for t in trs])
        self.v, self.a, self.tc = vids[0], auds[0], tcs[0]
        vt, at, tt = trs[self.v], trs[self.a], trs[self.tc]
        if vt.fourcc != "avc1":
            raise Fail("video %s not supported" % vt.fourcc)
        e = vt.entry; i = e.find(b"avcC"); av = e[i + 4:]
        if i < 0 or (av[4] & 3) != 3 or (av[5] & 31) != 1:
            raise Fail("avcC missing, NAL length not 4 bytes or not one SPS")
        sl = struct.unpack_from(">H", av, 6)[0]
        self.sps = parse_sps(av[8:8 + sl])
        self.vdelta = RB.main_delta(vt); self.vts = vt.timescale
        if sum(n for n, d in vt.stts if d != self.vdelta) > 1:
            raise Fail("video frame durations vary")
        self.ref_ctts = []
        for n, d in (vt.ctts or []):
            self.ref_ctts += [struct.unpack(">i", struct.pack(">I", d))[0]] * n
        if any(c % self.vdelta for c in self.ref_ctts):
            raise Fail("ctts not in whole frames")
        self.aconst = at.const_size
        if not self.aconst or any(d != 1 for n, d in at.stts):
            raise Fail("sound index not understood")
        self.abpf = at.bytes_per_frame or self.aconst
        self.spc = Counter(at.spc_list()).most_common(1)[0][0]
        self.achunk = self.spc * self.abpf
        self.fpc = Counter(vt.spc_list()).most_common(1)[0][0]
        tch = list(tt.chunks())
        md = [x for x in mp4lib.top_level(path) if x[0] == b"mdat"][0]
        self.data_start = md[1] + md[2]
        if len(tch) != 1 or tch[0][0] != self.data_start or tch[0][3] != 4:
            raise Fail("reference timecode sample is not the first 4 bytes of the data")
        self.maxframe = max(vt.sizes)
        self.stss = set(vt.stss or [])


def nal_at(src, p, end):
    if p + 8 > end:
        return "end" if p < end else None
    h = src.get(p, 6)
    L = struct.unpack_from(">I", h)[0]; b0 = h[4]
    if L < 2 or L > (32 << 20) or b0 & 0x80:
        return None
    t = b0 & 31
    if t not in (1, 5, 6):
        return None
    if t in (1, 5) and not (h[5] & 0x80):        # first_mb_in_slice must be 0 (one slice per frame)
        return None
    if t == 5 and ((b0 >> 5) & 3) == 0:
        return None
    if p + 4 + L > end:
        return "end"
    return t, L


def parse_vchunk(P, src, pos, end, nmax):
    """frames [(offset, size, key, poc_lsb, ref, frame_num)] of the picture chunk at pos, the end of the last whole
    frame, and why the chunk ended"""
    frames = []; start = None; p = pos; last = pos
    while len(frames) < nmax:
        n = nal_at(src, p, end)
        if n == "end":
            return frames, last, "end"
        if n is None:
            return frames, last, ("stop" if frames else "nostart")
        t, L = n
        if start is None:
            start = p
        if t in (1, 5):
            try:
                first, st, pps, fn, idr, lsb, ref = slice_info(P.sps, src.get(p + 4, min(L, 64)))
            except Fail:
                return frames, last, ("stop" if frames else "nostart")
            if first != 0 or pps != 0 or st not in (0, 1, 2) or (idr and st != 2):
                return frames, last, ("stop" if frames else "nostart")
            frames.append((start, p + 4 + L - start, idr, lsb, ref, fn)); start = None; last = p + 4 + L
        p += 4 + L
    return frames, last, "full"


def scan(P, src, start, end):
    """[tmcd][chunks ...] from start (the data start).  Returns frames, picture chunks, sound chunks, breaks, why it
    ended."""
    frames = []; vch = []; ach = []; breaks = []; ended = None
    pos = start + 4
    while pos < end:
        fr, pend, why = parse_vchunk(P, src, pos, end, P.fpc)
        if fr and why != "nostart":
            if why == "end":
                vch.append((fr[0][0], len(fr))); frames += fr
                ended = "end of file inside picture chunk at %d (%d whole frames kept)" % (pos, len(fr)); break
            vch.append((fr[0][0], len(fr))); frames += fr
            pos = pend
            # a sound chunk must follow, then a picture chunk (or the end)
            if pos + P.achunk > end:
                ended = "end of file inside sound chunk at %d" % pos; break
            nxt = pos + P.achunk
            f2, e2, w2 = parse_vchunk(P, src, nxt, end, 1)
            if nxt < end and not f2 and w2 != "end":
                breaks.append({"at": pos, "why": "no picture after sound chunk", "frames_in_chunk": len(fr)})
                ended = "layout break at %d" % pos; break
            ach.append((pos, P.spc)); pos = nxt
            continue
        # not a picture chunk: must be a sound chunk followed by a picture chunk
        if pos + P.achunk > end:
            ended = "end of file inside sound chunk at %d" % pos; break
        nxt = pos + P.achunk
        f2, e2, w2 = parse_vchunk(P, src, nxt, end, 1)
        if nxt < end and not f2 and w2 != "end":
            breaks.append({"at": pos, "why": "neither picture nor sound chunk", "head": src.get(pos, 16).hex()})
            ended = "layout break at %d" % pos; break
        ach.append((pos, P.spc)); pos = nxt
    return frames, vch, ach, breaks, ended


def display_order(P, frames):
    """display index of every frame: frames before the IDR period + POC / step (POC type 0; step = the POC distance
    between neighbouring frames, 2 for frame coding).  A frame cut off at the end leaves a hole in these numbers."""
    maxlsb = 1 << P.sps["log2_poc"]
    pocs = []; gop = -1; pmsb = plsb = 0
    for o, s, idr, lsb, ref, fn in frames:
        if idr:
            gop += 1; pmsb = plsb = 0
        if gop < 0:
            raise Fail("first frame is not an IDR frame")
        if lsb < plsb and plsb - lsb >= maxlsb // 2:
            msb = pmsb + maxlsb
        elif lsb > plsb and lsb - plsb > maxlsb // 2:
            msb = pmsb - maxlsb
        else:
            msb = pmsb
        pocs.append((gop, msb + lsb))
        if ref:
            pmsb, plsb = msb, lsb
    step = 0
    for g, poc in pocs:
        step = math.gcd(step, poc)
    step = step or 1
    count = Counter(g for g, poc in pocs)
    base = {}; b = 0
    for g in sorted(count):
        base[g] = b; b += count[g]
    disp = [base[g] + poc // step for g, poc in pocs]
    last = max(count)
    for g in count:                       # every IDR period but the last must be whole
        if g != last and sorted(d for (gg, poc), d in zip(pocs, disp) if gg == g) != list(range(base[g], base[g] + count[g])):
            raise Fail("IDR period %d has a hole in its display order" % g)
    if len(set(disp)) != len(disp):
        raise Fail("two frames with the same display position")
    return disp, step


def keep_whole(frames, disp):
    """the longest decode-order prefix whose frames fill display positions 0..n-1 without a hole (frames after it
    belong to a group cut off by the end of the file)"""
    n = 0; top = -1
    for k, d in enumerate(disp):
        top = max(top, d)
        if top == k:
            n = k + 1
    return n


def ctts_box(offsets):
    runs = []
    for c in offsets:
        if runs and runs[-1][1] == c:
            runs[-1][0] += 1
        else:
            runs.append([1, c])
    return b"\0\0\0\0" + struct.pack(">I", len(runs)) + b"".join(struct.pack(">Ii", n, c) for n, c in runs)


_orig_build_stbl = RB.build_stbl


def build_stbl_ctts(stsd, pl, D):
    kids = _orig_build_stbl(stsd, pl, D)
    if pl.get("ctts") is not None:
        i = [k for k, (t, b) in enumerate(kids) if t == b"stts"][0]
        kids.insert(i + 1, [b"ctts", ctts_box(pl["ctts"])])
    return kids


RB.build_stbl = build_stbl_ctts


def selftest(P, nbytes):
    vt, at = P.trs[P.v], P.trs[P.a]
    src = Src(P.path); end = min(P.data_start + nbytes, src.size)
    frames, vch, ach, breaks, ended = scan(P, src, P.data_start, end)
    want_f = []
    for off, si, n, b in vt.chunks():
        p = off
        for k in range(n):
            s = vt.sizes[si + k]
            if p + s <= end:
                want_f.append((p, s, (si + k + 1) in P.stss))
            p += s
    got_f = [(o, s, k) for o, s, k, l, r, fn in frames]
    want_a = [(off, n) for off, si, n, b in at.chunks() if off + n * P.abpf <= end]
    disp, step = display_order(P, frames)
    nk = keep_whole(frames, disp)
    ct = [(disp[k] - k) * P.vdelta for k in range(nk)]
    ok = (got_f == want_f[:len(got_f)] and len(want_f) - len(got_f) <= P.fpc and not breaks
          and ach == want_a[:len(ach)] and len(want_a) - len(ach) <= 1 and ct == P.ref_ctts[:nk])
    res = {"bytes": end - P.data_start, "frames_found": len(got_f), "frames_in_index": len(want_f),
           "frames_kept": nk, "sound_chunks_found": len(ach), "sound_chunks_in_index": len(want_a),
           "ctts_same": ct == P.ref_ctts[:nk], "breaks": breaks, "ended": ended, "ok": ok}
    if not ok:
        for k, (g, w) in enumerate(zip(got_f, want_f)):
            if g != w:
                res["first_frame_difference"] = {"index": k, "found": g, "expected": w}; break
        for k, (g, w) in enumerate(zip(ct, P.ref_ctts)):
            if g != w:
                res["first_ctts_difference"] = {"index": k, "found": g, "expected": w}; break
        raise Fail("self-test failed: %s" % json.dumps(res))
    return res


def main(argv):
    args = []; dry = False; allow = 0; i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--dry":
            dry = True
        elif a == "--allow":
            i += 1; allow = int(argv[i])
        else:
            args.append(a)
        i += 1
    if len(args) != 3:
        print(__doc__); return 2
    ref, broken, out = args
    t0 = time.time(); res = {"reference": ref, "broken": broken, "out": out}
    try:
        if os.path.lexists(out):
            raise Fail("output exists")
        if RP.on_source(out):
            raise Fail("refusing to write on the source volume")
        P = Profile(ref)
        res["layout"] = {"sps": P.sps, "frames_per_chunk": P.fpc, "sound_frames_per_chunk": P.spc,
                         "sound_chunk_bytes": P.achunk, "frame_rate": "%d/%d" % (P.vts, P.vdelta)}
        bsize = os.path.getsize(broken)
        top = list(mp4lib.top_level(broken))
        md = [x for x in top if x[0] == b"mdat"]
        if not md or md[0][2] != 8:
            raise Fail("no mdat with an 8-byte header in the broken file")
        mpos = md[0][1]; dstart = mpos + 8
        res["selftest"] = selftest(P, bsize - dstart)
        src = Src(broken)
        rsrc = Src(ref)
        if src.get(0, 20) != rsrc.get(0, 20):
            raise Fail("ftyp differs from the reference")
        res["timecode_sample"] = src.get(dstart, 4).hex()
        frames, vch, ach, breaks, ended = scan(P, src, dstart, bsize)
        res.update(frames_found=len(frames), picture_chunks=len(vch), sound_chunks=len(ach), breaks=breaks,
                   ended=ended)
        if len(breaks) > allow:
            raise Fail("%d places where the layout breaks" % len(breaks))
        disp, step = display_order(P, frames)
        nk = keep_whole(frames, disp)
        res["frames_left_out_at_end"] = len(frames) - nk
        if len(frames) - nk > 2 * P.fpc:
            raise Fail("%d frames after the last whole group: a hole before the end" % (len(frames) - nk))
        frames = frames[:nk]
        # picture chunks cut to the kept frames
        vplan = []; left = nk
        for off, n in vch:
            if left <= 0:
                break
            vplan.append((off, min(n, left))); left -= n
        ct = [(disp[k] - k) * P.vdelta for k in range(nk)]
        res.update(frames=nk, key_frames=sum(1 for f in frames if f[2]),
                   reorder_pattern_same_as_reference=ct == P.ref_ctts[:nk])
        plan = {P.v: {"chunks": vplan, "sizes": [f[1] for f in frames], "durs": [(nk, P.vdelta)],
                      "sync": [k + 1 for k, f in enumerate(frames) if f[2]], "ctts": ct}}
        # sound is written ahead of the picture: keep only the sound that the kept picture covers
        want = int(round(nk * P.vdelta / P.vts * P.trs[P.a].timescale)); ach2 = []; got = 0
        for o, n in ach:
            if got >= want:
                break
            k = min(n, want - got); ach2.append((o, k)); got += k
        res["sound_seconds_left_out_at_end"] = round((sum(n for o, n in ach) - got) / P.trs[P.a].timescale, 3)
        ach = ach2
        total = sum(n for o, n in ach)
        if ach:
            plan[P.a] = {"chunks": ach, "const": P.aconst, "count": total, "durs": [(total, 1)]}
        tt = P.trs[P.tc]
        plan[P.tc] = {"chunks": [(dstart, 1)], "const": 4, "count": 1,
                      "durs": [(1, int(round(nk * P.vdelta / P.vts * tt.timescale)))]}
        ctime = int(os.stat(broken).st_mtime) + RB.MAC_EPOCH
        moov, dur = RB.build_moov(P, plan, 0, ctime)
        res.update(seconds=round(dur, 3), video_seconds=round(nk * P.vdelta / P.vts, 3),
                   sound_seconds=round(total / P.trs[P.a].timescale, 3), moov_bytes=len(moov))
        if dry:
            res.update(ok=True, dry=True)
        else:
            if bsize - mpos > 0xFFFFFFFF:
                raise Fail("mdat too large for its 8-byte header")
            tmp = out + ".partial"
            os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
            with open(broken, "rb") as f, open(tmp, "xb") as o:
                left = bsize
                while left:
                    d = f.read(min(64 << 20, left))
                    if not d:
                        raise Fail("broken file shorter than expected")
                    o.write(d); left -= len(d)
                o.write(moov)
                o.seek(mpos); o.write(struct.pack(">I", bsize - mpos))
                o.flush(); os.fsync(o.fileno())
            os.rename(tmp, out)
            st = os.stat(broken); os.utime(out, (st.st_atime, st.st_mtime))
            res.update(ok=True, output_bytes=os.path.getsize(out))
    except Fail as e:
        res.update(ok=False, error=str(e))
    res["took_s"] = round(time.time() - t0, 1)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
