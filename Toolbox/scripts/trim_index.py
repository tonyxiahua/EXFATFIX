#!/usr/bin/python3
"""
trim_index.py - make the surviving beginning of a cut-off MP4/MOV whose index (moov) is at the START playable on its
own, exactly.  The index is rewritten in place so that every track ends with its last sample (frame, sound block,
timecode) that lies completely inside the surviving part, and no track runs longer than the picture; the bytes this
frees become a 'free' box right after the index; the media-data box is resized to what survives.  Every byte of
picture and sound stays exactly where it was, all other boxes (camera metadata, RED/Fuji/Sony notes) are kept as they
are.  Read-only on the input; writes only OUT_ROOT/<relative path> (via .partial) and one JSON line per file to LOG.

  trim_index.py MIRROR_ROOT OUT_ROOT LOG [--no-check] RELATIVE_PATH...

The result is decoded whole with ffmpeg (unless --no-check or the codec is one ffmpeg cannot decode, e.g. RED NR3D);
a file with decoding errors stays as .partial and is reported.
"""
import os, sys, struct, json, time, subprocess

CONT = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts"}


class Fail(Exception):
    pass


def boxes(buf, s, e):
    p = s
    while p + 8 <= e:
        size, typ = struct.unpack_from(">I4s", buf, p); hs = 8
        if size == 1:
            size = struct.unpack_from(">Q", buf, p + 8)[0]; hs = 16
        elif size == 0:
            size = e - p
        if size < hs or p + size > e:
            raise Fail("bad box at %d" % p)
        yield typ, p, hs, size
        p += size


def tree(buf, s, e):
    return [[t, tree(buf, p + hs, p + sz) if t in CONT else bytes(buf[p + hs:p + sz])] for t, p, hs, sz in boxes(buf, s, e)]


def ser(nodes):
    out = []
    for t, b in nodes:
        b = ser(b) if isinstance(b, list) else b
        out.append(struct.pack(">I4s", 8 + len(b), t) + b)
    return b"".join(out)


def node(nodes, t):
    for n in nodes:
        if n[0] == t:
            return n
    return None


def fb(b):
    return b[:4]


def runs_take(runs, k):
    """(count, value) runs cut to the first k samples"""
    out = []; left = k
    for n, v in runs:
        if left <= 0:
            break
        m = min(n, left); out.append([m, v]); left -= m
    return out


def parse_runs(b, signed=False):
    n = struct.unpack_from(">I", b, 4)[0]
    return [list(struct.unpack_from(">I" + ("i" if signed else "I"), b, 8 + 8 * i)) for i in range(n)]


def pack_runs(head, runs, signed=False):
    return head + struct.pack(">I", len(runs)) + b"".join(struct.pack(">I" + ("i" if signed else "I"), n, v) for n, v in runs)


def hd_get(b, kind):
    v = b[0]
    if kind == "tkhd":
        return struct.unpack_from(">Q", b, 28)[0] if v == 1 else struct.unpack_from(">I", b, 20)[0]
    ts = struct.unpack_from(">I", b, 20 if v == 1 else 12)[0]
    du = struct.unpack_from(">Q", b, 24)[0] if v == 1 else struct.unpack_from(">I", b, 16)[0]
    return ts, du


def hd_set(b, kind, dur):
    b = bytearray(b); v = b[0]
    if kind == "tkhd":
        struct.pack_into(">Q" if v == 1 else ">I", b, 28 if v == 1 else 20, dur)
    else:
        struct.pack_into(">Q" if v == 1 else ">I", b, 24 if v == 1 else 16, dur)
    return bytes(b)


class Track:
    def __init__(self, trak):
        self.trak = trak
        self.mdia = node(trak, b"mdia")[1]; self.minf = node(self.mdia, b"minf")[1]
        self.stbl = node(self.minf, b"stbl")[1]
        self.handler = node(self.mdia, b"hdlr")[1][8:12]
        self.ts, self.mdur = hd_get(node(self.mdia, b"mdhd")[1], "mdhd")
        self.tid = struct.unpack_from(">I", node(trak, b"tkhd")[1], 20 if node(trak, b"tkhd")[1][0] == 1 else 12)[0]
        g = lambda t: (node(self.stbl, t) or [None, None])[1]
        sz = g(b"stsz")
        if sz is None:
            raise Fail("no stsz (stz2 not handled)")
        self.const, self.count = struct.unpack_from(">II", sz, 4)
        self.sizes = None if self.const else struct.unpack_from(">%dI" % self.count, sz, 12)
        co = g(b"stco"); c64 = g(b"co64")
        if co is not None:
            n = struct.unpack_from(">I", co, 4)[0]; self.offs = struct.unpack_from(">%dI" % n, co, 8); self.co = b"stco"
        else:
            n = struct.unpack_from(">I", c64, 4)[0]; self.offs = struct.unpack_from(">%dQ" % n, c64, 8); self.co = b"co64"
        sc = g(b"stsc"); n = struct.unpack_from(">I", sc, 4)[0]
        self.stsc = [list(struct.unpack_from(">III", sc, 8 + 12 * i)) for i in range(n)]
        self.stts = parse_runs(g(b"stts"))

    def chunks(self):
        """(chunk index 0-based, offset, first sample 0-based, samples)"""
        s = 0; nch = len(self.offs)
        for ei, (first, spc, sdi) in enumerate(self.stsc):
            last = (self.stsc[ei + 1][0] - 1) if ei + 1 < len(self.stsc) else nch
            for c in range(first - 1, last):
                yield c, self.offs[c], s, spc, sdi
                s += spc

    def whole(self, size):
        """samples (in order) lying completely inside the first size bytes, and chunks used"""
        k = 0; kc = 0
        for c, off, s0, n, sdi in self.chunks():
            p = off; got = 0
            for q in range(n):
                ss = self.const or self.sizes[s0 + q]
                if p + ss > size:
                    break
                p += ss; got += 1
            k = s0 + got; kc = c + (1 if got else 0)
            if got < n:
                break
        return k, kc

    def start_time(self, k):
        t = 0; left = k
        for n, d in self.stts:
            m = min(n, left); t += m * d; left -= m
            if left <= 0:
                break
        return t

    def count_before(self, T):
        """samples whose start time is before T (track timescale)"""
        t = 0; k = 0
        for n, d in self.stts:
            if t + n * d <= T:
                t += n * d; k += n
            else:
                k += -(-(T - t) // d) if d else n
                break
        return k


def trim(src, dst, check=True, size=None, pread=None, header_only=False):
    """size, pread(n, offset): read the source through pread and treat it as size bytes long (used by tail_partial.py
    for a file put together on the fly); by default the file src is read.
    header_only: write nothing; return (the new bytes for offsets 0 .. start of the media data, info) - the same
    length as before, so a caller can put them over the start of a copy it made and cut that copy to size."""
    if pread is None:
        size = os.path.getsize(src)
        fdi = os.open(src, os.O_RDONLY)
        pread = lambda n, off: os.pread(fdi, n, off)
    else:
        fdi = None
    head = pread(min(size, 64 << 20), 0)
    top = []
    p = 0; moov_at = None; mdat_at = None
    while p + 8 <= size:
        b = pread(16, p)
        if len(b) < 8:
            break
        bs, bt = struct.unpack_from(">I4s", b, 0); hs = 8
        if bs == 1:
            bs = struct.unpack_from(">Q", b, 8)[0]; hs = 16
        elif bs == 0:
            bs = size - p
        top.append((bt, p, hs, bs))
        if bt == b"moov":
            moov_at = (p, hs, bs)
        if bt == b"mdat":
            mdat_at = (p, hs, bs)
            break
        p += bs
    if fdi is not None:
        os.close(fdi)
    if not moov_at or not mdat_at or moov_at[0] > mdat_at[0]:
        raise Fail("index is not at the start")
    mp, mhs, msz = moov_at
    if mp + msz > len(head) or mdat_at[0] + mdat_at[1] > len(head):
        raise Fail("index or the start of the media data beyond the first 64 MB")
    moov = tree(head, mp + mhs, mp + msz)
    traks = [n for n in moov if n[0] == b"trak"]
    T = [Track(n[1]) for n in traks]
    mvhd = node(moov, b"mvhd"); mts, mdur0 = hd_get(mvhd[1], "mvhd")
    vids = [t for t in T if t.handler == b"vide"]
    if not vids:
        raise Fail("no video track")
    keep = {}
    for t in T:
        keep[id(t)] = t.whole(size)
    # the picture decides where the file ends: its kept samples' time; no other track may run longer
    v = vids[0]; kv = keep[id(v)][0]
    if kv == 0:
        raise Fail("no complete video frame")
    tend = v.start_time(kv) / v.ts                         # seconds of picture kept (decode time)
    info = dict(video_frames_kept=kv, video_frames_all=v.count)
    newtr = []; dropped = []
    for t, n in zip(T, traks):
        k, kc = keep[id(t)]
        if t is not v:
            k = min(k, t.count_before(int(tend * t.ts)))
            # chunks needed for k samples
            kc = 0
            for c, off, s0, nn, sdi in t.chunks():
                if s0 >= k:
                    break
                kc = c + 1
        if k == 0:
            dropped.append(t.tid); continue
        st = t.stbl; new = []
        for typ, body in st:
            if typ == b"stsz":
                body = fb(body) + (struct.pack(">II", t.const, k) if t.const else
                                   struct.pack(">II", 0, k) + struct.pack(">%dI" % k, *t.sizes[:k]))
            elif typ in (b"stco", b"co64"):
                fmt = ">%d" % kc + ("I" if typ == b"stco" else "Q")
                body = fb(body) + struct.pack(">I", kc) + struct.pack(fmt, *t.offs[:kc])
            elif typ == b"stsc":
                ent = [e[:] for e in t.stsc if e[0] <= kc]
                # samples in the last kept chunk
                s_before = 0; last_n = None
                for c, off, s0, nn, sdi in t.chunks():
                    if c == kc - 1:
                        last_n = k - s0; last_sdi = sdi; break
                if last_n is not None and last_n != ent[-1][1]:
                    if ent[-1][0] == kc:
                        ent[-1][1] = last_n
                    else:
                        ent.append([kc, last_n, last_sdi])
                body = fb(body) + struct.pack(">I", len(ent)) + b"".join(struct.pack(">III", *e) for e in ent)
            elif typ == b"stts":
                r = runs_take(t.stts, k)
                if t is not v:            # the last sample may not run past the picture's end
                    end = int(round(tend * t.ts)); s_last = t.start_time(k - 1)
                    d_last = max(1, end - s_last)
                    if r[-1][1] > d_last:
                        if r[-1][0] > 1:
                            r[-1][0] -= 1; r.append([1, d_last])
                        else:
                            r[-1][1] = d_last
                t.kept_dur = sum(a * b for a, b in r)
                body = pack_runs(fb(body), r)
            elif typ == b"ctts":
                body = pack_runs(fb(body), runs_take(parse_runs(body, body[0] == 1), k), body[0] == 1)
            elif typ in (b"stss", b"stps"):
                n0 = struct.unpack_from(">I", body, 4)[0]
                s = [x for x in struct.unpack_from(">%dI" % n0, body, 8) if x <= k]
                body = fb(body) + struct.pack(">I", len(s)) + struct.pack(">%dI" % len(s), *s)
            elif typ == b"sdtp":
                body = body[:4 + k]
            elif typ == b"sbgp":
                vv = body[0]; hdr = 12 if vv == 1 else 8
                n0 = struct.unpack_from(">I", body, hdr)[0]
                r = runs_take([list(struct.unpack_from(">II", body, hdr + 4 + 8 * i)) for i in range(n0)], k)
                body = body[:hdr] + struct.pack(">I", len(r)) + b"".join(struct.pack(">II", a, b_) for a, b_ in r)
            elif typ in (b"stz2",):
                raise Fail("stz2 not handled")
            new.append([typ, body])
        if not hasattr(t, "kept_dur"):
            t.kept_dur = t.start_time(k)
        node(t.minf, b"stbl")[1] = new
        md = node(t.mdia, b"mdhd"); md[1] = hd_set(md[1], "mdhd", t.kept_dur)
        # edit list: keep empty edits and the media start, shorten the media segment
        seg_total = 0
        ed = node(n[1], b"edts")
        if ed and node(ed[1], b"elst"):
            el = node(ed[1], b"elst"); b = el[1]; vv = b[0]; ne = struct.unpack_from(">I", b, 4)[0]; q = 8; ents = []
            for _ in range(ne):
                if vv == 1:
                    d, m, r_ = struct.unpack_from(">QqI", b, q); q += 20
                else:
                    d, m, r_ = struct.unpack_from(">IiI", b, q); q += 12
                ents.append([d, m, r_])
            out = []; media_left = t.kept_dur
            for d, m, r_ in ents:
                if m == -1:
                    out.append([d, m, r_]); seg_total += d; continue
                if media_left <= 0:
                    break
                avail = max(0, t.kept_dur - m) if m >= 0 else 0
                dd = min(d, int(avail * mts / t.ts)) if d else int(avail * mts / t.ts)
                out.append([dd, m, r_]); seg_total += dd; media_left = 0
            el[1] = b[:4] + struct.pack(">I", len(out)) + b"".join(
                struct.pack(">QqI" if vv == 1 else ">IiI", *e) for e in out)
        else:
            seg_total = int(t.kept_dur * mts / t.ts)
        th = node(n[1], b"tkhd"); th[1] = hd_set(th[1], "tkhd", seg_total)
        t.seg_total = seg_total
        newtr.append(t)
    # references to dropped tracks (e.g. a timecode track whose sample is missing)
    for t, n in zip(T, traks):
        tr = node(n[1], b"tref")
        if tr and dropped:
            body = tr[1]; keep_b = b""
            for rt, rp, rhs, rs in boxes(body, 0, len(body)):
                ids = struct.unpack_from(">%dI" % ((rs - rhs) // 4), body, rp + rhs)
                ids = [x for x in ids if x not in dropped]
                if ids:
                    keep_b += struct.pack(">I4s", 8 + 4 * len(ids), rt) + struct.pack(">%dI" % len(ids), *ids)
            tr[1] = keep_b
    moov = [n for n in moov if not (n[0] == b"trak" and any(
        struct.unpack_from(">I", node(n[1], b"tkhd")[1], 20 if node(n[1], b"tkhd")[1][0] == 1 else 12)[0] == d
        for d in dropped))]
    mvhd = node(moov, b"mvhd"); mvhd[1] = hd_set(mvhd[1], "mvhd", max(t.seg_total for t in newtr))
    body = ser(moov)
    new_moov = struct.pack(">I4s", 8 + len(body), b"moov") + body
    room = msz - len(new_moov)
    if room != 0 and room < 8:
        raise Fail("no room for the padding box (%d bytes)" % room)
    pad = struct.pack(">I4s", room, b"free") + bytes(room - 8) if room else b""
    # media data box: resized to what survives
    dp, dhs, dsz = mdat_at
    hdr = bytearray(head[dp:dp + dhs])
    new_len = size - dp
    if dhs == 16:
        struct.pack_into(">Q", hdr, 8, new_len)
    elif new_len <= 0xFFFFFFFF:
        struct.pack_into(">I", hdr, 0, new_len)
    if header_only:
        info.update(seconds=round(tend, 3), tracks_dropped=dropped, bytes=size)
        out = head[:mp] + new_moov + pad + head[mp + msz:dp] + bytes(hdr)
        if len(out) != dp + dhs:
            raise Fail("new header has another length")
        return out, info
    tmp = dst + ".partial"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(tmp, "wb") as fo:
        fo.write(head[:mp]); fo.write(new_moov); fo.write(pad)
        fo.write(head[mp + msz:dp]); fo.write(bytes(hdr))
        pos = dp + dhs; left = size - pos
        while left > 0:
            d = pread(min(64 << 20, left), pos)
            if not d:
                raise Fail("input shorter than expected")
            fo.write(d); left -= len(d); pos += len(d)
        fo.flush(); os.fsync(fo.fileno())
    info.update(seconds=round(tend, 3), tracks_dropped=dropped, bytes=size)
    return tmp, info


def nr3d(path):
    """None when the file has no RED NR3D track; else (frames with a wrong header, frames checked)"""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import mp4lib
    moov, _ = mp4lib.read_moov(path)
    trs = mp4lib.tracks(moov)
    if not any(t.fourcc == "NR3D" for t in trs):
        return None
    bad = n = 0
    with open(path, "rb") as f:
        for off, ti, si, cnt, nb in mp4lib.file_chunks(trs):
            if trs[ti].fourcc != "NR3D":
                continue
            p = off
            for q in range(cnt):
                ss = trs[ti].sample_size(si + q); f.seek(p); b = f.read(28); n += 1
                if not (len(b) == 28 and int.from_bytes(b[:4], "big") == ss and b[4:8] == b"NRAW"
                        and b[8:16] == b"\x00\x00\x00\x0cNRFM" and b[24:28] == b"NRFH"):
                    bad += 1
                p += ss
    return bad, n


def main():
    MIR, OUT, LOG = sys.argv[1:4]
    args = sys.argv[4:]; check = True
    if args and args[0] == "--no-check":
        check = False; args = args[1:]
    for rel in args:
        src = os.path.join(MIR, rel); dst = os.path.join(OUT, rel); row = dict(path=rel); t0 = time.time()
        try:
            if os.path.lexists(dst):
                raise Fail("a file exists there already")
            tmp, info = trim(src, dst)
            row.update(info)
            if check and nr3d(tmp) is not None:
                # RED R3D NE: ffmpeg cannot decode it; every kept frame must start with its own RED frame header
                bad, n = nr3d(tmp)
                row.update(frames_checked=n, frames_bad=bad, check="RED frame headers (no RED decoder here)")
                if bad or not n:
                    raise Fail("RED frame headers wrong; left at " + tmp)
            elif check:
                r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", tmp, "-f", "null", "-"],
                                   capture_output=True, text=True)
                errs = [l for l in r.stderr.split("\n") if l.strip()]
                row.update(decode_errors=len(errs), first_errors=errs[:3])
                if errs:
                    raise Fail("decoding errors; left at " + tmp)
            ext = os.path.splitext(dst)[1]
            os.rename(tmp, dst)
            st = os.stat(src); os.utime(dst, (st.st_mtime, st.st_mtime))
            row.update(result="playable", dest=dst, checked=check)
        except Fail as e:
            row.update(result="failed", why=str(e))
        row["took_s"] = round(time.time() - t0, 1)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
