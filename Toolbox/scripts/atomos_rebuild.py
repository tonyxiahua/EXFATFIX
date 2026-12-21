#!/usr/bin/python3
"""
atomos_rebuild.py - give a cut Atomos Ninja recording (HEVC picture + PCM sound) a new index (moov), so the part that
is there plays.  Reads the broken file and a healthy reference recording from the same recorder; writes OUT only.

  atomos_rebuild.py REFERENCE BROKEN OUT [--selftest-bytes N] [--dry] [--allow N]

The recorder writes picture and sound in turns, every chunk on a 512-byte boundary:
  [ftyp][mdat header][timecode sample at 48][zeros to 512][12 HEVC frames][zeros to 512][24024 sound frames, filler
  to 512][12 HEVC frames] ...
Each HEVC frame is a run of length-prefixed NAL units: a key frame starts with VPS/SPS/PPS, every frame with a slice
whose first_slice_segment_in_pic_flag is set.  The tool
  1. learns the layout from the reference (frames per chunk, sound frames per chunk and their size, NAL types,
     slices per frame) and checks that the reference's own index follows it from start to end;
  2. self-test: scans the reference's first N bytes (default: as many as the broken file has) the same way and must
     find exactly the frames (place, size, key frame) and sound chunks its index lists there;
  3. scans the broken file.  Every place where the layout breaks is listed; with more than --allow (default 0) such
     places nothing is written;
  4. writes BROKEN's bytes unchanged (only the mdat size is set to the bytes that are there), then a new moov made
     from the reference's (same tracks and codec settings; the reference's own notes (udta/meta) are left out).
     Frames and sound cut off by the end of the file are left out of the index.
Prints one JSON line.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, struct, time
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib, rebuild_index as RB

A512 = 512
PRE = (32, 33, 34, 35, 39)          # VPS SPS PPS AUD prefix-SEI: start a new frame when they follow a slice


class Fail(Exception):
    pass


def up(x, a=A512):
    return x + (-x) % a


class Src:
    """reads through a 16 MB window"""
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
        kinds = [t.handler for t in trs]
        vids = [i for i, t in enumerate(trs) if t.handler == "vide"]
        auds = [i for i, t in enumerate(trs) if t.handler == "soun"]
        tcs = [i for i, t in enumerate(trs) if t.fourcc == "tmcd"]
        if len(vids) != 1 or len(auds) != 1 or len(vids) + len(auds) + len(tcs) != len(trs):
            raise Fail("reference tracks not understood: %s" % [(t.fourcc, t.handler) for t in trs])
        self.v, self.a = vids[0], auds[0]; self.tc = tcs[0] if tcs else None
        vt, at = trs[self.v], trs[self.a]
        if vt.fourcc not in ("hvc1", "hev1") or vt.ctts:
            raise Fail("video %s (ctts %s) not supported" % (vt.fourcc, bool(vt.ctts)))
        e = vt.entry; i = e.find(b"hvcC")
        if i < 0 or (e[i + 4 + 21] & 3) != 3:
            raise Fail("hvcC missing or NAL length is not 4 bytes")
        self.vdelta = RB.main_delta(vt); self.vts = vt.timescale
        if sum(n for n, d in vt.stts if d != self.vdelta) > 1:      # (stts only: durations() would list every sample)
            raise Fail("video frame durations vary")
        ae = at.entry; ver = struct.unpack_from(">H", ae, 16)[0]
        ch, bits = struct.unpack_from(">HH", ae, 24)
        if ver == 1:
            self.abpf = struct.unpack_from(">I", ae, 44)[0]
        elif ver == 0:
            self.abpf = ch * bits // 8
        else:
            raise Fail("sound description version %d not supported" % ver)
        if self.abpf != ch * bits // 8:
            raise Fail("sound bytes per frame %d != %d channels x %d bits" % (self.abpf, ch, bits))
        self.channels, self.bits = ch, bits
        self.aconst = at.const_size
        if not self.aconst or any(d != 1 for n, d in at.stts):
            raise Fail("sound index not understood")
        self.fpc = Counter(n for off, si, n, b in vt.chunks()).most_common(1)[0][0]
        self.spc = Counter(n for off, si, n, b in at.chunks()).most_common(1)[0][0]
        self.aspan = up(self.spc * self.abpf)
        # the reference's own index must follow the layout from start to end
        allc = mp4lib.file_chunks(trs)
        av = [c for c in allc if c[1] in (self.v, self.a)]
        first = av[0]
        if first[1] != self.v or first[0] != A512:
            raise Fail("reference does not start with a picture chunk at 512")
        for k, c in enumerate(av):
            off, ti, si, n, b = c
            if off % A512:
                raise Fail("reference chunk at %d not on 512" % off)
            want = self.v if k % 2 == 0 else self.a
            if ti != want:
                raise Fail("reference chunks do not alternate at %d" % off)
            last = k == len(av) - 1
            if ti == self.v:
                if n != self.fpc and not (last or k == len(av) - 2):
                    raise Fail("reference picture chunk with %d frames at %d" % (n, off))
                if not last and av[k + 1][0] != up(off + b):
                    raise Fail("reference: sound chunk not right after picture chunk at %d" % off)
            else:
                if n != self.spc and not (last or k == len(av) - 2):
                    raise Fail("reference sound chunk with %d frames at %d" % (n, off))
                if not last and av[k + 1][0] != off + up(n * self.abpf):
                    raise Fail("reference: picture chunk not right after sound chunk at %d" % off)
        if self.tc is not None:
            tch = list(trs[self.tc].chunks())
            if len(tch) != 1 or tch[0][2] != 1 or tch[0][0] + tch[0][3] > A512:
                raise Fail("reference timecode sample not in the first 512 bytes")
            self.tc_off, self.tc_size = tch[0][0], tch[0][3]
        self.n_ref_frames = vt.nsamples
        self.nal_types = None; self.spf = None; self.spf_fixed = None; self.b1s = None    # learned by the self-test

    def summary(self):
        t = self.trs
        return {"video": t[self.v].fourcc, "audio": "%s %dch %dbit" % (t[self.a].fourcc, self.channels, self.bits),
                "timecode": self.tc is not None, "frames_per_chunk": self.fpc, "sound_frames_per_chunk": self.spc,
                "sound_chunk_bytes_on_disk": self.aspan, "frame_rate": "%d/%d" % (self.vts, self.vdelta)}


def nal_at(src, p, end, types, b1s=None):
    """(type, length, first_slice_flag) of the NAL unit at p; 'end' if it runs past end; None if not a NAL unit.
    types / b1s: the NAL types and second header bytes (layer 0, temporal id) the reference uses"""
    if p + 7 > end:
        return "end" if p < end else None
    h = src.get(p, 7)
    L = struct.unpack_from(">I", h, 0)[0]
    b0, b1 = h[4], h[5]
    if L < 3 or L > (64 << 20) or b0 & 0x80 or (b0 & 1) or (b1 >> 3) or not (b1 & 7):
        return None
    if b1s is not None and b1 not in b1s:
        return None
    t = (b0 >> 1) & 63
    if types is not None and t not in types:
        return None
    if p + 4 + L > end:
        return "end"
    return t, L, (h[6] >> 7) if t < 32 else None


def parse_vchunk(src, pos, end, nmax, types, spf=None, b1s=None):
    """frames [(offset, size, key, slices)] of the picture chunk at pos, the end of its last NAL unit, and why the
    chunk ended: 'full' (nmax frames of spf slices each), 'stop' (zeros/other data follow), 'end' (end of file inside
    a frame: that frame is left out), 'more' (a frame beyond nmax starts right away), 'nostart' (pos is not the start
    of a frame).  spf: slices per frame when the recorder always uses the same number (a frame is then complete with
    its last slice, so sound that follows a chunk ending exactly on 512 is never read as one more slice)"""
    frames = []; cur = None; p = pos
    while True:
        if len(frames) == nmax:
            return frames, p, "full"
        n = nal_at(src, p, end, types, b1s)
        if n == "end":
            return frames, (frames[-1][0] + frames[-1][1]) if frames else pos, "end"
        if n is None:
            if cur is not None and cur[1]:
                frames.append((cur[0], p - cur[0], cur[2], cur[1]))
            return frames, p, ("stop" if frames else "nostart")
        t, L, first = n
        sl = t < 32
        if cur is None:
            if not (t in PRE or (sl and first == 1)):
                return frames, p, ("stop" if frames else "nostart")
            cur = [p, 0, False]
        elif cur[1] and ((not sl and t in PRE) or (sl and first == 1)):
            frames.append((cur[0], p - cur[0], cur[2], cur[1]))
            if len(frames) == nmax:
                return frames, p, "more"
            cur = [p, 0, False]
        if sl:
            cur[1] += 1; cur[2] = cur[2] or 16 <= t <= 21
        p += 4 + L
        if spf and sl and cur[1] == spf:
            frames.append((cur[0], p - cur[0], cur[2], cur[1])); cur = None


def chunk_ok(src, fr, pend, why, fpc):
    """a whole picture chunk: fpc frames, then zeros up to the next 512 boundary"""
    return len(fr) == fpc and why in ("stop", "full") and not src.get(pend, up(pend) - pend).strip(b"\0")


def scan(P, src, start, end, types, max_search=64 << 20):
    """walk the chunks from start; returns frames, picture chunks, sound chunks and the places where the layout
    breaks"""
    frames = []; vchunks = []; achunks = []; breaks = []; ended = None
    pv = lambda q: parse_vchunk(src, q, end, P.fpc, types, P.spf_fixed, P.b1s)
    pos = start
    while pos < end:
        fr, pend, why = pv(pos)
        if why != "end" and not chunk_ok(src, fr, pend, why, P.fpc):
            # not the expected picture chunk: look for the next place where one starts
            q = pos + A512; found = None
            while q < min(end, pos + max_search):
                f2, e2, w2 = pv(q)
                if f2 and (w2 == "end" or chunk_ok(src, f2, e2, w2, P.fpc)):
                    found = q; break
                q += A512
            breaks.append({"at": pos, "why": why, "frames_parsed": len(fr), "next_picture_chunk": found,
                           "skipped": (found - pos) if found else None,
                           "head": src.get(pos, 16).hex()})
            if found is None:
                ended = "no picture chunk found after %d" % pos; break
            pos = found; continue
        if fr:
            vchunks.append((fr[0][0], len(fr))); frames += fr
        if why == "end":
            ended = "end of file inside picture chunk at %d (%d whole frames kept)" % (pos, len(fr)); break
        apos = up(pend)
        if apos + P.spc * P.abpf > end:
            ended = "end of file inside sound chunk at %d" % apos; break
        nxt = apos + P.aspan
        if nxt >= end:
            achunks.append((apos, P.spc)); ended = "end of file right after sound chunk at %d" % apos; break
        f2, e2, w2 = pv(nxt)
        if f2 or w2 == "end":
            achunks.append((apos, P.spc)); pos = nxt; continue
        # the next picture chunk is not where it should be
        q = apos + A512; found = None
        while q < min(end, apos + max_search):
            f3, e3, w3 = pv(q)
            if f3 and (w3 == "end" or chunk_ok(src, f3, e3, w3, P.fpc)):
                found = q; break
            q += A512
        breaks.append({"at": apos, "why": "no picture chunk after sound chunk", "next_picture_chunk": found,
                       "gap_bytes": (found - apos) if found else None, "head": src.get(nxt, 16).hex()})
        if found is None:
            ended = "no picture chunk found after %d" % apos; break
        pos = found
    return frames, vchunks, achunks, breaks, ended


def selftest(P, nbytes):
    """scan the reference's first nbytes and compare with its own index"""
    vt, at = P.trs[P.v], P.trs[P.a]
    src = Src(P.path); end = min(nbytes, src.size)
    # learn NAL types and slices per frame from the first chunks the index lists
    types = Counter(); spf = Counter(); b1s = Counter()
    for off, si, n, b in list(vt.chunks())[:60]:
        fr, pend, why = parse_vchunk(src, off, off + b, n, None)
        if len(fr) != n or pend != off + b:
            raise Fail("self-test: reference chunk at %d does not split into its %d frames (%s)" % (off, n, why))
        for k, (o, s, key, nsl) in enumerate(fr):
            if s != vt.sizes[si + k] or key != ((si + k + 1) in P.stss):
                raise Fail("self-test: frame %d at %d: size/key differ from the index" % (si + k, o))
            spf[nsl] += 1
            q = o
            while q < o + s:
                h = src.get(q, 6); L = struct.unpack_from(">I", h)[0]
                types[(h[4] >> 1) & 63] += 1; b1s[h[5]] += 1; q += 4 + L
    P.nal_types = set(types); P.spf = dict(spf); P.b1s = set(b1s)
    P.spf_fixed = next(iter(spf)) if len(spf) == 1 else None
    frames, vchunks, achunks, breaks, ended = scan(P, src, A512, end, P.nal_types)
    want_f = []
    for off, si, n, b in vt.chunks():
        p = off
        for k in range(n):
            s = vt.sizes[si + k]
            if p + s <= end:
                want_f.append((p, s, (si + k + 1) in P.stss))
            p += s
    want_a = [(off, n) for off, si, n, b in at.chunks() if off + n * P.abpf <= end]
    got_f = [(o, s, k) for o, s, k, nsl in frames]
    # the scan leaves out a sound chunk that is cut, and the frames after the last whole picture chunk may be cut
    ok = (got_f == want_f[:len(got_f)] and len(want_f) - len(got_f) <= P.fpc and not breaks
          and achunks == want_a[:len(achunks)] and len(want_a) - len(achunks) <= 1)
    res = {"bytes": end, "frames_found": len(got_f), "frames_in_index": len(want_f), "sound_chunks_found": len(achunks),
           "sound_chunks_in_index": len(want_a), "breaks": len(breaks), "ended": ended,
           "nal_types": sorted(P.nal_types), "nal_header_byte2": sorted(P.b1s), "slices_per_frame": P.spf, "ok": ok}
    if not ok:
        for k, (g, w) in enumerate(zip(got_f, want_f)):
            if g != w:
                res["first_frame_difference"] = {"index": k, "found": g, "expected": w}; break
        raise Fail("self-test failed: %s" % json.dumps(res))
    return res


def build(P, frames, vchunks, achunks, src_size, ctime):
    plan = {}
    nv = len(frames)
    plan[P.v] = {"chunks": vchunks, "sizes": [s for o, s, k, n in frames], "durs": [(nv, P.vdelta)],
                 "sync": [i + 1 for i, f in enumerate(frames) if f[2]]}
    total = sum(n for o, n in achunks)
    if achunks:
        plan[P.a] = {"chunks": achunks, "const": P.aconst, "count": total, "durs": [(total, 1)]}
    if P.tc is not None:
        tt = P.trs[P.tc]
        plan[P.tc] = {"chunks": [(P.tc_off, 1)], "const": P.tc_size, "count": 1,
                      "durs": [(1, int(round(nv * P.vdelta / P.vts * tt.timescale)))]}
    moov, dur = RB.build_moov(P, plan, 0, ctime)
    return moov, dur, total


def main(argv):
    args = []; nself = None; dry = False; allow = 0; i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--selftest-bytes":
            i += 1; nself = int(argv[i])
        elif a == "--dry":
            dry = True
        elif a == "--allow":
            i += 1; allow = int(argv[i])
        else:
            args.append(a)
        i += 1
    if len(args) != 3:
        print(__doc__); return 2
    ref, broken, out = args
    t0 = time.time()
    res = {"reference": ref, "broken": broken, "out": out}
    try:
        if os.path.lexists(out):
            raise Fail("output exists")
        if RP.on_source(out):
            raise Fail("refusing to write on the source volume")
        P = Profile(ref)
        P.stss = set(P.trs[P.v].stss or [])
        res["layout"] = P.summary()
        bsize = os.path.getsize(broken)
        res["selftest"] = selftest(P, nself or bsize)
        src = Src(broken)
        top = list(mp4lib.top_level(broken))
        hd = src.get(0, A512); rh = Src(ref).get(0, A512)
        if hd[:32] != rh[:32]:
            raise Fail("ftyp differs from the reference")
        if hd[36:40] != b"mdat" or struct.unpack_from(">I", hd, 32)[0] != 1:
            raise Fail("no 64-bit mdat header at 32")
        if hd[56:512].strip(b"\0"):
            raise Fail("bytes 56..512 are not empty")
        declared = struct.unpack_from(">Q", hd, 40)[0]
        res["mdat_size_declared"] = declared; res["bytes_there"] = bsize
        res["timecode_sample"] = hd[48:52].hex() if P.tc is not None else None
        frames, vchunks, achunks, breaks, ended = scan(P, src, A512, bsize, P.nal_types)
        res.update(frames=len(frames), key_frames=sum(1 for f in frames if f[2]), picture_chunks=len(vchunks),
                   sound_chunks=len(achunks), breaks=breaks[:50], n_breaks=len(breaks), ended=ended,
                   slices_per_frame=dict(Counter(f[3] for f in frames)))
        if not frames:
            raise Fail("no frames found")
        if frames[0][2] is False:
            raise Fail("first frame is not a key frame")
        if len(breaks) > allow:
            raise Fail("%d places where the layout breaks (allowed %d)" % (len(breaks), allow))
        ctime = int(os.stat(broken).st_mtime) + RB.MAC_EPOCH
        moov, dur, total = build(P, frames, vchunks, achunks, bsize, ctime)
        res.update(seconds=round(dur, 3), video_seconds=round(len(frames) * P.vdelta / P.vts, 3),
                   sound_seconds=round(total / P.trs[P.a].timescale, 3), moov_bytes=len(moov))
        if dry:
            res["ok"] = True; res["dry"] = True
        else:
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
                o.seek(40); o.write(struct.pack(">Q", bsize - 32))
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
