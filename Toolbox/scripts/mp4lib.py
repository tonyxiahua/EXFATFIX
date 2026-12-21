#!/usr/bin/python3
"""
mp4lib.py - small read-only reader for MP4 / QuickTime files, shared by rebuild_index.py and used for analysis.

  mp4lib.py FILE [N]    print the top-level boxes, every track and the first N chunks in file order
"""
import os, sys, struct
from collections import Counter


def u32(b, p):
    return struct.unpack_from(">I", b, p)[0]


def iter_boxes(buf, start=0, end=None):
    """(type, pos, header_size, size) of the boxes in buf[start:end]"""
    end = len(buf) if end is None else end
    pos = start
    while pos + 8 <= end:
        size, typ = struct.unpack_from(">I4s", buf, pos)
        hs = 8
        if size == 1:
            if pos + 16 > end:
                return
            size = struct.unpack_from(">Q", buf, pos + 8)[0]; hs = 16
        elif size == 0:
            size = end - pos
        if size < hs or pos + size > end:
            return
        yield typ, pos, hs, size
        pos += size


def top_level(path):
    """top-level boxes of a file: (type, offset, header_size, size); the last one may reach past the end of a cut file"""
    out = []
    fsize = os.path.getsize(path)
    with open(path, "rb") as f:
        pos = 0
        while pos + 8 <= fsize:
            f.seek(pos); h = f.read(16)
            size, typ = struct.unpack(">I4s", h[:8]); hs = 8
            if size == 1 and len(h) >= 16:
                size = struct.unpack(">Q", h[8:16])[0]; hs = 16
            elif size == 0:
                size = fsize - pos
            if size < hs:
                out.append((typ, pos, hs, None)); break
            out.append((typ, pos, hs, size))
            pos += size
    return out


def find(buf, start, end, path):
    """(pos, header_size, size) of the first box along path (list of types) inside buf[start:end]"""
    for typ, pos, hs, size in iter_boxes(buf, start, end):
        if typ == path[0]:
            if len(path) == 1:
                return pos, hs, size
            r = find(buf, pos + hs, pos + size, path[1:])
            if r:
                return r
    return None


def read_moov(path):
    """bytes of the moov box and its file offset, or (None, None)"""
    for typ, pos, hs, size in top_level(path):
        if typ == b"moov" and size:
            with open(path, "rb") as f:
                f.seek(pos)
                return f.read(size), pos
    return None, None


class Track:
    def __init__(self, buf, tpos, ths, tsize):
        self.buf = buf; self.pos = tpos; self.size = tsize
        s, e = tpos + ths, tpos + tsize
        p, hs, n = find(buf, s, e, [b"tkhd"]); b = p + hs
        self.track_id = u32(buf, b + (20 if buf[b] == 1 else 12))
        p, hs, n = find(buf, s, e, [b"mdia", b"mdhd"]); b = p + hs
        if buf[b] == 1:
            self.timescale = u32(buf, b + 20); self.duration = struct.unpack_from(">Q", buf, b + 24)[0]
        else:
            self.timescale = u32(buf, b + 12); self.duration = u32(buf, b + 16)
        p, hs, n = find(buf, s, e, [b"mdia", b"hdlr"]); b = p + hs
        self.handler = buf[b + 8:b + 12].decode("latin-1")
        p, hs, n = find(buf, s, e, [b"mdia", b"minf", b"stbl"])
        self.stbl = (p, hs, n)
        bs, be = p + hs, p + n
        p, hs, n = find(buf, bs, be, [b"stsd"]); b = p + hs
        self.stsd_box = buf[p:p + n]
        self.stsd_entries = u32(buf, b + 4)
        esz = u32(buf, b + 8)
        self.fourcc = buf[b + 12:b + 16].decode("latin-1")
        self.entry = buf[b + 8:b + 8 + esz]

        def body(t):
            r = find(buf, bs, be, [t])
            return r[0] + r[1] if r else None
        b = body(b"stts"); n = u32(buf, b + 4)
        self.stts = [struct.unpack_from(">II", buf, b + 8 + 8 * i) for i in range(n)]
        b = body(b"ctts"); self.ctts = None
        if b is not None:
            n = u32(buf, b + 4); fmt = ">Ii" if buf[b] == 1 else ">II"
            self.ctts = [struct.unpack_from(fmt, buf, b + 8 + 8 * i) for i in range(n)]
        b = body(b"stss"); self.stss = None
        if b is not None:
            n = u32(buf, b + 4); self.stss = list(struct.unpack_from(">%dI" % n, buf, b + 8))
        b = body(b"stsz")
        if b is not None:
            self.const_size = u32(buf, b + 4); cnt = u32(buf, b + 8)
            self.sizes = None if self.const_size else list(struct.unpack_from(">%dI" % cnt, buf, b + 12))
            self.nsamples = cnt
        else:
            b = body(b"stz2"); fs = buf[b + 7]; cnt = u32(buf, b + 8); self.const_size = 0
            if fs == 16:
                self.sizes = list(struct.unpack_from(">%dH" % cnt, buf, b + 12))
            elif fs == 8:
                self.sizes = list(buf[b + 12:b + 12 + cnt])
            else:
                raw = buf[b + 12:b + 12 + (cnt + 1) // 2]
                self.sizes = [(raw[i // 2] >> (4 if i % 2 == 0 else 0)) & 15 for i in range(cnt)]
            self.nsamples = cnt
        b = body(b"stsc"); n = u32(buf, b + 4)
        self.stsc = [struct.unpack_from(">III", buf, b + 8 + 12 * i) for i in range(n)]
        b = body(b"stco")
        if b is not None:
            n = u32(buf, b + 4); self.chunk_offsets = list(struct.unpack_from(">%dI" % n, buf, b + 8)); self.co64 = False
        else:
            b = body(b"co64"); n = u32(buf, b + 4); self.chunk_offsets = list(struct.unpack_from(">%dQ" % n, buf, b + 8)); self.co64 = True
        self.other_stbl = [t.decode("latin-1") for t, _, _, _ in iter_boxes(buf, bs, be)
                           if t not in (b"stsd", b"stts", b"ctts", b"stss", b"stsz", b"stz2", b"stsc", b"stco", b"co64")]
        self.bytes_per_frame = self._bpf()

    def _bpf(self):
        """bytes per stsz 'sample' for sound tracks whose stsz counts audio frames of size 1 (old QuickTime style)"""
        if self.handler != "soun" or self.const_size != 1:
            return self.const_size or None
        e = self.entry; ver = struct.unpack_from(">H", e, 16)[0]
        if ver == 1:
            return u32(e, 16 + 20 + 8)          # bytes per frame (v1 extension: samplesPerPacket, bytesPerPacket, bytesPerFrame, bytesPerSample)
        ch, bits = struct.unpack_from(">HH", e, 24)
        return ch * bits // 8

    def spc_list(self):
        nch = len(self.chunk_offsets); spc = [0] * nch
        for i, (fc, n, sdi) in enumerate(self.stsc):
            last = self.stsc[i + 1][0] - 1 if i + 1 < len(self.stsc) else nch
            for c in range(fc - 1, last):
                spc[c] = n
        return spc

    def sample_size(self, i):
        return self.const_size if self.const_size else self.sizes[i]

    def chunks(self):
        """[(offset, first_sample, n_samples, bytes)] of this track"""
        out = []; si = 0
        bpf = self.bytes_per_frame
        for off, n in zip(self.chunk_offsets, self.spc_list()):
            if self.const_size:
                b = n * (bpf or self.const_size)
            else:
                b = sum(self.sizes[si:si + n])
            out.append((off, si, n, b)); si += n
        return out

    def durations(self):
        out = []
        for n, d in self.stts:
            out.extend([d] * n)
        return out


def tracks(moov):
    out = []
    for typ, pos, hs, size in iter_boxes(moov, 8, len(moov)):
        if typ == b"trak":
            out.append(Track(moov, pos, hs, size))
    return out


def file_chunks(trs):
    """all chunks of all tracks in file order: [(offset, track_index, first_sample, n_samples, bytes)]"""
    allc = []
    for ti, t in enumerate(trs):
        for off, si, n, b in t.chunks():
            allc.append((off, ti, si, n, b))
    allc.sort()
    return allc


def describe(path, nshow=40):
    print("file", path, os.path.getsize(path))
    print("top:", " ".join(f"{t.decode('latin-1')}@{p}+{s}" for t, p, h, s in top_level(path)))
    moov, mpos = read_moov(path)
    if moov is None:
        print("no moov"); return
    trs = tracks(moov)
    with open(path, "rb") as f:
        for ti, t in enumerate(trs):
            ch = t.chunks(); spc = Counter(n for _, _, n, _ in ch)
            sz = (f"const {t.const_size} bpf {t.bytes_per_frame}" if t.const_size else
                  f"min {min(t.sizes)} max {max(t.sizes)} avg {sum(t.sizes) // max(1, len(t.sizes))}")
            st = Counter()
            for n_, d_ in t.stts:
                st[d_] += n_
            print(f"[{ti}] id {t.track_id} {t.handler} {t.fourcc} ts {t.timescale} dur {t.duration} samples {t.nsamples} chunks {len(ch)} "
                  f"size {sz} stts {st.most_common(3)} "
                  f"spc {spc.most_common(4)} stss {None if t.stss is None else len(t.stss)} ctts {None if t.ctts is None else len(t.ctts)} "
                  f"stsd_entries {t.stsd_entries} entry {len(t.entry)}B other {t.other_stbl}")
            for off, si, n, b in ch[:3]:
                f.seek(off); print(f"     chunk@{off} n {n} bytes {b} head {f.read(24).hex()}")
        allc = file_chunks(trs)
        print("first chunks in file order (offset track n bytes gap-to-next):")
        for i, (off, ti, si, n, b) in enumerate(allc[:nshow]):
            gap = allc[i + 1][0] - (off + b) if i + 1 < len(allc) else None
            print(f"  {off:>12} t{ti} n{n:<4} {b:>9} gap {gap}")
        gaps = Counter((allc[i + 1][0] - (allc[i][0] + allc[i][4])) for i in range(len(allc) - 1))
        print("gap histogram:", gaps.most_common(6))
        seq = " ".join(str(c[1]) for c in allc[:120])
        print("track order:", seq)


if __name__ == "__main__":
    describe(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 40)
