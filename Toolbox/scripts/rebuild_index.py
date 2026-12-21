#!/usr/bin/python3
"""
rebuild_index.py - make a cut-off or headless DJI (Osmo Pocket 3 style) or ProRes (iPhone / recorder style) MP4-MOV
playable again by rebuilding its index (the 'moov' box) from the data itself.  An intact clip from the same camera
with the same settings serves as the template (track list, codec configuration, audio format).

Why: a camera writes the index at the END of the file.  When the end is lost, players refuse the file although the
picture and sound data are still there.  untrunc (github.com/anthwlock/untrunc) repairs Sony and Atomos Ninja files,
but not these two layouts:
  groups   (DJI)     every frame is preceded by one record of each private per-frame track (djmd, dbgi: protobuf,
                     their length is written in them); the HEVC/H.264 frame is a run of length-prefixed NAL units;
                     AAC audio lies between a frame and the next group and is split into AAC frames by tools/aacsplit
  aligned  (ProRes)  every chunk starts on an aligned offset (16 KiB); a ProRes frame carries its own size ('icpf');
                     a PCM chunk is the data up to the zero padding, in multiples of the recorder's audio block
Read-only on REF and BROKEN; writes only OUT (a new file).

  rebuild_index.py [--piece] [--start N] [--time UNIX] [--check] REF BROKEN OUT
     --piece   BROKEN is a piece from the middle of a recording (no file start); the result starts at the first
               keyframe that lies completely inside the piece, sound is shifted to stay in sync with the picture
     --start   byte offset in BROKEN where the data to use begins (pieces only; default 0)
     --time    creation time to write, Unix seconds (default: modification time of BROKEN for a file start,
               0 = unknown for a piece)
     --check   decode the result with ffmpeg and count decoding errors
     --sound-offset-ms X   (ProRes) the sound starts X ms before the picture; used only when the file holds no
               crash-recovery index of its own.  The recorder starts the sound 40-90 ms before the picture and
               notes the exact value only in its indexes; without one, the typical value of the camera is best.
  iPhone-style recorders write a crash-recovery index ('hoov') and movie fragments between the chunks a few seconds
  into the recording.  When the file start holds one, it is used as the template instead of the reference: its
  track descriptions, recording date, place and the start of sound and picture belong to the file itself.
  Prints one JSON line with the result.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, json, subprocess, time, math, statistics, tempfile
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

TOOLS = os.path.dirname(os.path.abspath(__file__))
AACSPLIT = os.path.join(TOOLS, "aacsplit")
FFMPEG = RP.tool("ffmpeg")
FFPROBE = RP.tool("ffprobe")
PRORES = {"apch", "apcn", "apcs", "apco", "ap4h", "ap4x"}
HEVC = {"hvc1", "hev1"}
AVC = {"avc1", "avc3"}
PCM = {"lpcm", "sowt", "twos", "in24", "in32", "fl32", "fl64"}
MAC_EPOCH = 2082844800
# ProRes frame_rate_code -> (timescale, frame duration)
PRORES_RATE = {1: (24000, 1001), 2: (600, 25), 3: (600, 24), 4: (30000, 1001), 5: (600, 20), 6: (600, 12),
               7: (60000, 1001), 8: (600, 10), 9: (600, 6), 10: (120000, 1001), 11: (600, 5)}


class Fail(Exception):
    pass


class Src:
    """reader with one large window; the scans move forward, so the disk is read sequentially"""

    def __init__(self, path, win=64 << 20):
        self.f = open(path, "rb"); self.size = os.path.getsize(path); self.win = win
        self.base = 0; self.buf = b""

    def _fill(self, pos, n):
        self.f.seek(pos); self.buf = self.f.read(max(self.win, n)); self.base = pos

    def get(self, pos, n):
        if not (self.base <= pos and pos + n <= self.base + len(self.buf)):
            self._fill(pos, n)
        o = pos - self.base
        return self.buf[o:o + n]

    def find(self, pat, pos, end):
        """first offset in [pos, end) where pat starts, or -1"""
        end = min(end, self.size - len(pat) + 1)
        if pos >= end:
            return -1
        if not (self.base <= pos and end + len(pat) - 1 <= self.base + len(self.buf)):
            self._fill(pos, end - pos + len(pat))
        o = self.buf.find(pat, pos - self.base, end - self.base + len(pat) - 1)
        return -1 if o < 0 else o + self.base


# ---------------------------------------------------------------------------------------------------- data parsers
def varint(b, p):
    v = 0; s = 0
    for i in range(10):
        if p + i >= len(b):
            return None, 0
        c = b[p + i]; v |= (c & 0x7f) << s; s += 7
        if not c & 0x80:
            return v, i + 1
    return None, 0


def pb_valid(b):
    """b is exactly one protobuf message (known wire types, ends at its end)"""
    p = 0; n = len(b)
    while p < n:
        tag, k = varint(b, p)
        if tag is None or tag >> 3 == 0:
            return False
        p += k; wt = tag & 7
        if wt == 0:
            v, k = varint(b, p)
            if v is None:
                return False
            p += k
        elif wt == 1:
            p += 8
        elif wt == 5:
            p += 4
        elif wt == 2:
            L, k = varint(b, p)
            if L is None:
                return False
            p += k + L
        else:
            return False
    return p == n


def pb_sample(src, pos, end, main_tag, maxlen, strict):
    """length of one protobuf-framed record at pos: length-delimited fields up to and including the first field whose
    tag byte is main_tag (the first record of a file has extra header fields before it); None if it is not one"""
    p = pos
    for _ in range(16):
        h = src.get(p, 11)
        if len(h) < 2:
            return None
        tag = h[0]
        if tag & 0x80 or tag & 7 != 2 or tag >> 3 == 0:
            return None
        L, k = varint(h, 1)
        if L is None:
            return None
        q = p + 1 + k + L
        if q > end or q - pos > maxlen:
            return None
        if strict and not pb_valid(src.get(p + 1 + k, L)):
            return None
        p = q
        if tag == main_tag:
            return p - pos
    return None


def au_len(src, pos, end, codec, maxnal):
    """(bytes, keyframe) of one video frame made of 4-byte-length-prefixed NAL units at pos.  The frame ends where the
    next bytes are no NAL unit, or start the next frame.  None if pos starts no frame, or if the data ends before it
    is certain that the frame is complete."""
    p = pos; vcl = False; key = False
    while True:
        if p + 7 > end:
            return None
        h = src.get(p, 7)
        L = (h[0] << 24) | (h[1] << 16) | (h[2] << 8) | h[3]
        ok = 2 <= L <= maxnal and not h[4] & 0x80
        if ok and codec == "hevc":
            t = (h[4] >> 1) & 63
            if (h[4] & 1) or (h[5] >> 3) or not (h[5] & 7) or 22 <= t <= 31 or t >= 41:
                ok = False
            elif t < 32:
                if vcl and h[6] & 0x80:
                    break                                   # first slice of the next picture
                vcl = True; key = key or 16 <= t <= 21
            elif vcl and t in (32, 33, 34, 35, 39):
                break                                       # parameter sets / delimiter / prefix SEI of the next frame
        elif ok:                                            # H.264
            t = h[4] & 31
            if t == 0 or t >= 24:
                ok = False
            elif t in (1, 5):
                if vcl and h[5] & 0x80:
                    break
                vcl = True; key = key or t == 5
            elif vcl and t in (6, 7, 8, 9):
                break
        if not ok:
            break
        if p + 4 + L > end:
            return None                                     # the last NAL unit is cut off
        p += 4 + L
    if not vcl:
        return None
    return p - pos, key


def esds_asc(entry):
    """AudioSpecificConfig bytes from an mp4a sample entry"""
    i = entry.find(b"esds")
    if i < 0:
        return None
    d = entry[i + 8:]

    def desc(q):
        tag = d[q]; q += 1; L = 0
        for _ in range(4):
            c = d[q]; q += 1; L = (L << 7) | (c & 0x7f)
            if not c & 0x80:
                break
        return tag, L, q
    tag, L, q = desc(0)
    if tag != 3:
        return None
    q += 2; fl = d[q]; q += 1
    if fl & 0x80:
        q += 2
    if fl & 0x40:
        q += 1 + d[q]
    if fl & 0x20:
        q += 2
    tag, L, q = desc(q)
    if tag != 4:
        return None
    tag, L, q = desc(q + 13)
    return d[q:q + L] if tag == 5 else None


def main_delta(t):
    c = Counter()
    for n, d in t.stts:
        c[d] += n
    return c.most_common(1)[0][0]


# ---------------------------------------------------------------------------------------------------- reference
class Profile:
    """what the reference teaches: tracks, their roles, the layout of the data and the codec details"""

    def __init__(self, path, moov=None, own=False):
        """path: the file the index describes.  moov: index bytes (default: the moov box of path).  own: the index is
        the damaged file's own crash-recovery index ('hoov'), so its date and metadata belong to the file"""
        self.path = path; self.own = own
        if moov is None:
            moov, _ = mp4lib.read_moov(path)
        if moov is None:
            raise Fail("the reference has no index (moov)")
        self.moov = moov
        trs = self.trs = mp4lib.tracks(moov)
        self.ftyp = b""
        with open(path, "rb") as f:
            for t, p, hs, s in mp4lib.top_level(path):
                if t == b"ftyp":
                    f.seek(p); self.ftyp = f.read(s)
        mv = mp4lib.find(moov, 8, len(moov), [b"mvhd"]); b = mv[0] + mv[1]
        self.movie_ts = mp4lib.u32(moov, b + (20 if moov[b] == 1 else 12))
        vids = [i for i, t in enumerate(trs) if t.handler == "vide"]
        if not vids:
            raise Fail("the reference has no video track")
        self.v = vids[0]; vt = trs[self.v]
        f4 = vt.fourcc
        self.vcodec = "prores" if f4 in PRORES else "hevc" if f4 in HEVC else "avc" if f4 in AVC else None
        if not self.vcodec:
            raise Fail("video codec %s is not supported" % f4)
        if vt.ctts:
            raise Fail("video with B-frames (ctts) is not supported")
        auds = [i for i, t in enumerate(trs) if t.handler == "soun"]
        self.a = auds[0] if auds else None
        at = trs[self.a] if self.a is not None else None
        self.acodec = None if at is None else "aac" if at.fourcc == "mp4a" else "pcm" if at.fourcc in PCM else None
        if at is not None and not self.acodec:
            raise Fail("audio codec %s is not supported" % at.fourcc)
        nv = vt.nsamples
        self.vdelta = main_delta(vt); self.vts = vt.timescale
        self.vsizes = vt.sizes or [vt.const_size] * nv
        self.maxnal = max(8 << 20, 4 * max(self.vsizes))
        self.per_frame = [i for i, t in enumerate(trs) if i not in (self.v, self.a) and t.handler != "tmcd"
                          and t.nsamples == nv and all(n == 1 for n in t.spc_list())]
        self.single = [i for i, t in enumerate(trs) if i not in (self.v, self.a) and i not in self.per_frame
                       and t.nsamples == 1]
        self.empty = [i for i, t in enumerate(trs) if t.nsamples == 0 and i not in (self.v, self.a)]
        rest = set(range(len(trs))) - {self.v, self.a} - set(self.per_frame) - set(self.single) - set(self.empty)
        if rest:
            raise Fail("tracks of unknown kind: " + ", ".join(trs[i].fourcc for i in sorted(rest)))
        allc = mp4lib.file_chunks(trs)
        at_pos = {(c[1], c[2]): i for i, c in enumerate(allc)}
        g = 0
        for c in allc:
            g = math.gcd(g, c[0])
        self.align = g if g >= 4096 else 1
        src = Src(path)
        # sound: delay between a picture and the sound written after it, used to keep pieces in sync
        self.latency = 0.0; self.sound_before_picture = 0.0
        if at is not None:
            self.adelta = main_delta(at); self.ats = at.timescale
            traks = [b for typ, b in tree(moov, 8, len(moov)) if typ == b"trak"]
            self.sound_before_picture = ref_media_time(traks[self.a]) / self.ats
            lat = []; nvb = 0; nab = 0
            for off, ti, si, n, b in allc:
                if ti == self.v:
                    nvb += n
                elif ti == self.a:
                    lat.append(nvb * self.vdelta / self.vts - nab * self.adelta / self.ats); nab += n
            self.latency = statistics.median(lat) if lat else 0.0
        self.maxaudio = 64 << 10        # how far to look for the next frame group (sound chunks, or junk without sound)
        if self.per_frame:
            self.layout = "groups"
            if self.vcodec == "prores":
                raise Fail("ProRes in frame groups is not supported")

            def before(k):
                i = at_pos[(self.v, k)] - 1; seq = []
                while i >= 0 and allc[i][1] not in (self.v, self.a):
                    seq.append(allc[i][1]); i -= 1
                return tuple(reversed(seq))
            orders = Counter(before(k) for k in range(1, min(nv, 600)))
            order, cnt = orders.most_common(1)[0]
            if set(order) != set(self.per_frame) or cnt < 0.98 * sum(orders.values()):
                raise Fail("the reference frames are not in fixed groups")
            self.order = list(order)
            self.first_extra = [i for i in before(0) if i not in self.order]
            for i in self.first_extra:
                if i not in self.single or not trs[i].const_size:
                    raise Fail("unexpected record before the first frame")
            if at is not None:
                if self.acodec != "aac":
                    raise Fail("only AAC sound is supported in frame groups")
                prev = {allc[at_pos[(self.a, si)] - 1][1] for off, si, n, b in at.chunks() if at_pos[(self.a, si)] > 0}
                if prev - {self.v, self.a}:
                    raise Fail("sound chunks do not follow frames")
                self.asc = esds_asc(at.entry)
                if not self.asc:
                    raise Fail("no AAC configuration in the reference")
                self.maxaudio = max(64 << 10, 3 * max(b for off, si, n, b in at.chunks()))
            self.pb = {}
            for i in self.order:
                t = trs[i]
                ch = [(off, b) for off, si, n, b in t.chunks()]
                sample = [c for c in ch[1:] if c[0] + c[1] <= 60 << 20][:300]
                tag = Counter(src.get(off, 1)[0] for off, sz in sample).most_common(1)[0][0]
                maxlen = 2 * max(b for off, b in ch) + 4096
                good = sum(1 for off, sz in sample if pb_sample(src, off, off + sz, tag, maxlen, False) == sz)
                strict = all(pb_sample(src, off, off + sz, tag, maxlen, True) == sz for off, sz in sample[:100])
                first = pb_sample(src, ch[0][0], ch[0][0] + ch[0][1], tag, maxlen, False) == ch[0][1]
                if not sample or good < 0.99 * len(sample) or not first:
                    raise Fail("track %s: records are not protobuf-framed" % t.fourcc)
                self.pb[i] = {"tag": tag, "maxlen": maxlen, "strict": strict}
        elif self.vcodec == "prores" and self.align > 1:
            self.layout = "aligned"
            h = src.get(vt.chunk_offsets[0], 24)
            if h[4:8] != b"icpf":
                raise Fail("the reference frames have no ProRes header")
            self.pr_hdr = struct.unpack_from(">H", h, 8)[0]
            self.pr_wh = struct.unpack_from(">HH", h, 16)
            self.pr_rate = h[21] & 15
            self.vmin = min(self.vsizes) // 4; self.vmax = max(self.vsizes) * 3
            if at is not None:
                if self.acodec != "pcm":
                    raise Fail("only PCM sound is supported with aligned chunks")
                spc = at.spc_list()
                self.agran = 0
                for n in spc:
                    self.agran = math.gcd(self.agran, n)
                self.bpf = at.bytes_per_frame
                self.acommon = [n for n, c in Counter(spc).most_common()]
                self.amax = max(spc) * self.bpf
            first_v = vt.chunk_offsets[0]
            self.first_extra = [i for i in self.single if trs[i].chunk_offsets[0] < first_v]
            if self.first_extra:
                raise Fail("records before the first ProRes frame are not supported")
        else:
            raise Fail("this layout is not supported (try untrunc)")


# ---------------------------------------------------------------------------------------------------- scans
def scan_groups(P, src, start, end, piece):
    """DJI style: [record of each per-frame track][frame][AAC chunk?] ...  Returns the samples found."""
    frames = []        # (records [(track, off, size)], (off, size, key))
    extra = []         # (track, off, size) written once before the first frame
    achunks = []       # (off, length) AAC chunks
    junk = 0

    def group_at(p, first, strict):
        items = []
        for i in P.order:
            pb = P.pb[i]
            L = pb_sample(src, p, end, pb["tag"], pb["maxlen"], strict and pb["strict"])
            if L is None:
                return None
            items.append((i, p, L)); p += L
        tries = [[]]
        if first and P.first_extra:
            ex = []; q = p
            for i in P.first_extra:
                sz = P.trs[i].const_size
                ex.append((i, q, sz)); q += sz
            tries = [ex, []]
        for ex in tries:
            q = p + sum(sz for i, o, sz in ex)
            au = au_len(src, q, end, P.vcodec, P.maxnal)
            if au is not None:
                return items, ex, (q, au[0], au[1]), q + au[0]
        return None

    def find_group(p, limit):
        tag = bytes([P.pb[P.order[0]]["tag"]])
        while True:
            c = src.find(tag, p, limit)
            if c < 0:
                return None, None
            g = group_at(c, False, True)
            if g is not None:
                return c, g
            p = c + 1

    pos = start; first = not piece
    g = group_at(pos, first, False) if not piece else None
    if piece:
        pos, g = find_group(start, min(end, start + (64 << 20)))
        if pos is None:
            raise Fail("no frame group found in the first 64 MB of the piece")
    elif g is None:
        raise Fail("the data does not start with a frame group like the reference's")
    while g is not None:
        items, ex, vid, nxt = g
        frames.append((items, vid)); extra.extend(ex)
        first = False
        tag = P.pb[P.order[0]]["tag"]
        h = src.get(nxt, 1)
        g2 = group_at(nxt, False, False) if h and h[0] == tag else None
        if g2 is not None:
            g = g2; continue
        q, g2 = find_group(nxt + 1, min(end, nxt + P.maxaudio))
        if q is None:
            break
        if P.a is not None:
            achunks.append((nxt, q - nxt))
        else:
            junk += q - nxt
        g = g2
    return frames, extra, achunks, junk


def prores_at(P, src, pos, end):
    if pos + 24 > end:
        return "end", 0
    h = src.get(pos, 24)
    if h[4:8] != b"icpf":
        return None, 0
    size = struct.unpack_from(">I", h, 0)[0]
    if not (P.vmin <= size <= P.vmax) or struct.unpack_from(">H", h, 8)[0] != P.pr_hdr or \
            struct.unpack_from(">HH", h, 16) != P.pr_wh:
        return None, 0
    if pos + size > end:
        return "end", 0
    return "ok", size


def pcm_len(P, src, pos, q):
    """number of PCM frames in the sound chunk at pos; the next chunk starts at q after zero padding"""
    G = P.agran * P.bpf; span = q - pos
    cands = []
    for k in range(span // G, 0, -1):
        L = k * G
        tail = src.get(pos + L, span - L)
        if tail == bytes(len(tail)):
            cands.append(L)
        else:
            break                      # longer candidates end in non-zero data; shorter ones would cut sound
    if not cands:
        return None
    # The padding to the next aligned offset is shorter than the alignment.  Longer candidates only take padding
    # zeros for sound; shorter ones would need the sound itself to end in exact digital zeros (microphones always
    # hiss), so the shortest candidate that leaves less than one alignment of padding is the chunk.
    pref = [L for L in cands if L > span - P.align] or cands
    return min(pref) // P.bpf


BOX_IN_DATA = (b"hoov", b"moof", b"free", b"skip", b"wide", b"uuid", b"mfra")


def box_at(src, pos, end):
    """('ok'|'end', type, size) of a box written between the chunks (Apple's crash-recovery index 'hoov', movie
    fragments 'moof', padding 'free'), or (None, None, 0)"""
    if pos + 8 > end:
        return "end", None, 0
    h = src.get(pos, 8)
    size = struct.unpack_from(">I", h, 0)[0]
    if h[4:8] in BOX_IN_DATA and 8 <= size <= (64 << 20):
        return ("ok" if pos + size <= end else "end"), h[4:8], size
    return None, None, 0


def scan_aligned(P, src, start, end, piece):
    """ProRes style: every chunk starts on an aligned offset; frames carry their size, sound chunks end in zeros.
    Boxes the recorder writes between the chunks (crash-recovery index, fragments) also start on aligned offsets."""
    A = P.align; base = start if piece else 0
    up = lambda x: x + ((base - x) % A)
    vchunks = []; sizes = []; achunks = []; bad_audio = 0; boxes = []
    pos = up(start)
    while pos < end:
        st, size = prores_at(P, src, pos, end)
        if st == "end":
            break
        if st == "ok":
            p = pos; n = 0
            while st == "ok":
                sizes.append(size); n += 1; p += size
                st, size = prores_at(P, src, p, end)
            vchunks.append((pos, n))
            pos = up(p)
            continue
        bs, bt, bsize = box_at(src, pos, end)
        if bs == "end":
            break
        if bs == "ok":
            boxes.append((pos, bt, bsize)); pos = up(pos + bsize); continue
        if not vchunks:
            pos += A; continue          # a piece: skip the partial chunk before the first whole frame
        q = pos + A; found = None
        limit = min(end, pos + P.amax + 2 * A) if P.a is not None else min(end, pos + (64 << 20))
        while q < limit:
            st2, _ = prores_at(P, src, q, end)
            if st2 == "ok" or box_at(src, q, end)[0] == "ok":
                found = q; break
            if st2 == "end":
                break
            q += A
        if found is None:
            break
        if P.a is not None:
            n = pcm_len(P, src, pos, found)
            if n is None:
                bad_audio += 1
            else:
                achunks.append((pos, n))
        pos = found
    return vchunks, sizes, achunks, bad_audio, boxes


def hoov_edit(P):
    """(video lead, sound lead) in seconds from the empty edits of a crash-recovery index: the recorder starts the
    sound a little before the picture and notes both starts there (the final index turns this into a sound offset)"""
    leads = {}
    tr = tree(P.moov, 8, len(P.moov)); ti = 0
    for typ, body in tr:
        if typ != b"trak":
            continue
        e = node(body, b"edts")
        lead = 0
        if e and node(e[1], b"elst"):
            b = node(e[1], b"elst")[1]; v = b[0]; n = struct.unpack_from(">I", b, 4)[0]; p = 8
            for _ in range(n):
                d, m = struct.unpack_from(">Qq" if v == 1 else ">Ii", b, p); p += 20 if v == 1 else 12
                if m != -1:
                    break
                lead += d
        leads[ti] = lead / P.movie_ts; ti += 1
    return leads.get(P.v, 0.0), leads.get(P.a, 0.0)


def sound_lead(voffs, vcounts, ach, fdur, adur, latency):
    """Time (s) at which the first kept sound sample belongs, relative to the first kept frame, counted in the
    tracks' own sample time.  A camera writes the sound of a moment about `latency` seconds after the frame of that
    moment (learnt from the reference).  Each sound chunk therefore tells where the sound starts: frames before it x
    frame time - sound before it - latency.  The median over many chunks removes the jitter of single chunks.
    The caller subtracts the recorder's sound-before-picture offset (edit list), which the layout does not show."""
    import bisect
    cum = None
    if vcounts is not None:
        cum = [0]
        for n in vcounts:
            cum.append(cum[-1] + n)
    est = []; ab = 0
    for off, n in ach[:400]:
        k = bisect.bisect_left(voffs, off)
        nv = cum[k] if cum is not None else k
        est.append(nv * fdur - ab * adur); ab += n
    return statistics.median(est) - latency


def aac_split(P, src, achunks, workdir):
    """AAC frame sizes of every sound chunk, by tools/aacsplit on a temporary copy of the sound data"""
    fd, tmp = tempfile.mkstemp(prefix=".aac_", dir=workdir)
    res = []
    try:
        with os.fdopen(fd, "wb") as o:
            lines = []; t = 0
            for off, L in achunks:
                o.write(src.get(off, L)); lines.append("%d %d\n" % (t, L)); t += L
        r = subprocess.run([AACSPLIT, P.asc.hex(), tmp], input="".join(lines), capture_output=True, text=True)
        out = r.stdout.split("\n")
        for (off, L), line in zip(achunks, out):
            p = line.split()
            if len(p) >= 3 and p[1] == "OK":
                res.append([int(x) for x in p[3:]])
            else:
                res.append(None)
        res += [None] * (len(achunks) - len(res))
    finally:
        os.unlink(tmp)
    return res


# ---------------------------------------------------------------------------------------------------- moov writer
CONT = {b"moov", b"trak", b"edts", b"mdia", b"minf", b"stbl"}


def tree(buf, s, e):
    out = []
    for typ, pos, hs, size in mp4lib.iter_boxes(buf, s, e):
        out.append([typ, tree(buf, pos + hs, pos + size) if typ in CONT else bytes(buf[pos + hs:pos + size])])
    return out


def ser(nodes):
    out = []
    for typ, body in nodes:
        b = ser(body) if isinstance(body, list) else body
        out.append(struct.pack(">I4s", 8 + len(b), typ) + b)
    return b"".join(out)


def node(nodes, typ):
    for n in nodes:
        if n[0] == typ:
            return n
    return None


def patch_hd(body, kind, ctime=None, duration=None, timescale=None):
    b = bytearray(body); v = b[0]
    if kind == "tkhd":
        ct, mt, du, W, ts = (4, 12, 28, "Q", None) if v == 1 else (4, 8, 20, "I", None)
    else:
        ct, mt, du, W, ts = (4, 12, 24, "Q", 20) if v == 1 else (4, 8, 16, "I", 12)
    if ctime is not None:
        struct.pack_into(">" + W, b, ct, ctime); struct.pack_into(">" + W, b, mt, ctime)
    if duration is not None:
        if W == "I" and duration > 0xFFFFFFFF:
            raise Fail("duration too long for the header")
        struct.pack_into(">" + W, b, du, duration)
    if timescale is not None and ts is not None:
        struct.pack_into(">I", b, ts, timescale)
    return bytes(b)


def ref_media_time(trak_nodes):
    e = node(trak_nodes, b"edts")
    if not e:
        return 0
    el = node(e[1], b"elst")
    if not el:
        return 0
    b = el[1]; v = b[0]; n = struct.unpack_from(">I", b, 4)[0]; p = 8
    for _ in range(n):
        if v == 1:
            d, mt = struct.unpack_from(">Qq", b, p); p += 20
        else:
            d, mt = struct.unpack_from(">Ii", b, p); p += 12
        if mt != -1:
            return mt
    return 0


def fb(data):
    return b"\0\0\0\0" + data


def rle(values):
    out = []
    for v in values:
        if out and out[-1][1] == v:
            out[-1][0] += 1
        else:
            out.append([1, v])
    return out


def build_stbl(stsd, pl, D):
    kids = [[b"stsd", stsd]]
    durs = pl["durs"]
    kids.append([b"stts", fb(struct.pack(">I", len(durs)) + b"".join(struct.pack(">II", n, d) for n, d in durs))])
    if pl.get("sync") is not None:
        s = pl["sync"]
        kids.append([b"stss", fb(struct.pack(">I", len(s)) + struct.pack(">%dI" % len(s), *s))])
    if pl.get("const"):
        kids.append([b"stsz", fb(struct.pack(">II", pl["const"], pl["count"]))])
    else:
        s = pl["sizes"]
        kids.append([b"stsz", fb(struct.pack(">II", 0, len(s)) + struct.pack(">%dI" % len(s), *s))])
    runs = []; prev = None
    for ci, (off, n) in enumerate(pl["chunks"]):
        if n != prev:
            runs.append((ci + 1, n, 1)); prev = n
    kids.append([b"stsc", fb(struct.pack(">I", len(runs)) + b"".join(struct.pack(">III", *r) for r in runs))])
    offs = [off + D for off, n in pl["chunks"]]
    if offs and max(offs) > 0xFFFFFFFF:
        kids.append([b"co64", fb(struct.pack(">I", len(offs)) + struct.pack(">%dQ" % len(offs), *offs))])
    else:
        kids.append([b"stco", fb(struct.pack(">I", len(offs)) + struct.pack(">%dI" % len(offs), *offs))])
    return kids


def build_moov(P, plan, D, ctime):
    root = tree(P.moov, 8, len(P.moov))
    keep_ids = {P.trs[i].track_id for i in plan}
    out = []; ti = 0; movie_dur = 0
    for typ, body in root:
        if typ == b"trak":
            i = ti; ti += 1
            if i not in plan:
                continue
            pl = plan[i]; t = P.trs[i]
            ts = pl.get("ts") or t.timescale
            media_dur = sum(n * d for n, d in pl["durs"])
            seg = int(round(media_dur * P.movie_ts / ts))
            empty = int(round(pl.get("empty", 0.0) * P.movie_ts))
            media_time = pl["media_time"] if "media_time" in pl else ref_media_time(body)
            movie_dur = max(movie_dur, empty + seg)
            entries = ([(empty, -1)] if empty > 0 else []) + [(seg, media_time)]
            elst = [b"elst", fb(struct.pack(">I", len(entries)) +
                                 b"".join(struct.pack(">IiI", d, m, 0x10000) for d, m in entries))]
            new = []; had_edts = False
            for ctyp, cbody in body:
                if ctyp == b"tkhd":
                    cbody = patch_hd(cbody, "tkhd", ctime, empty + seg)
                elif ctyp == b"tref":
                    ids = []
                    for rt, rp, rhs, rs in mp4lib.iter_boxes(cbody, 0, len(cbody)):
                        ids += list(struct.unpack_from(">%dI" % ((rs - rhs) // 4), cbody, rp + rhs))
                    if any(x not in keep_ids for x in ids):
                        continue
                elif ctyp == b"edts":
                    cbody = [elst]; had_edts = True
                elif ctyp == b"mdia":
                    md = []
                    for mtyp, mbody in cbody:
                        if mtyp == b"mdhd":
                            mbody = patch_hd(mbody, "mdhd", ctime, media_dur, pl.get("ts"))
                        elif mtyp == b"minf":
                            mi = []
                            for ityp, ibody in mbody:
                                if ityp == b"stbl":
                                    ibody = build_stbl(node(ibody, b"stsd")[1], pl, D)
                                mi.append([ityp, ibody])
                            mbody = mi
                        md.append([mtyp, mbody])
                    cbody = md
                new.append([ctyp, cbody])
                if ctyp == b"tkhd" and not had_edts and (empty > 0 or media_time):
                    if not node(body, b"edts"):
                        new.append([b"edts", [elst]]); had_edts = True
            out.append([typ, new])
        elif typ == b"mvex":
            continue        # the rebuilt file does not use movie fragments
        elif typ in (b"udta", b"meta") and not P.own:
            continue        # the reference's own date, place and camera notes do not belong to this file
        else:
            out.append([typ, body])
    for n in out:
        if n[0] == b"mvhd":
            n[1] = patch_hd(n[1], "mvhd", ctime, movie_dur)
    return ser([[b"moov", out]]), movie_dur / P.movie_ts


# ---------------------------------------------------------------------------------------------------- main
def copy_range(src_path, o, a, b):
    with open(src_path, "rb") as f:
        f.seek(a); left = b - a
        while left > 0:
            d = f.read(min(64 << 20, left))
            if not d:
                raise Fail("source shorter than expected")
            o.write(d); left -= len(d)


def rebuild(ref, broken, out, piece=False, start=0, ctime_unix=None, check=False, sound_offset=None):
    """sound_offset: seconds the sound starts before the picture, used for ProRes files without their own
    crash-recovery index (default: the reference's)"""
    t0 = time.time(); own_lead = None
    if os.path.exists(out):
        raise Fail("output exists: " + out)
    P = Profile(ref)
    src = Src(broken)
    size = src.size
    info = {"layout": P.layout, "video": P.trs[P.v].fourcc, "audio": P.trs[P.a].fourcc if P.a is not None else None}
    top = mp4lib.top_level(broken) if not piece else []
    if not piece:
        md = [x for x in top if x[0] == b"mdat"]
        if not md:
            raise Fail("no mdat box at the start of the file")
        mpos, mhs = md[0][1], md[0][2]
        start = mpos + mhs; end = size
        if md[0][3]:
            end = min(size, mpos + md[0][3])
    else:
        end = size
    plan = {}
    if P.layout == "groups":
        frames, extra, achunks, junk = scan_groups(P, src, start, end, piece)
        if piece:          # start at the first keyframe; earlier frames cannot be decoded
            k0 = next((k for k, (it, vid) in enumerate(frames) if vid[2]), None)
            if k0 is None:
                raise Fail("no keyframe in the piece")
            cut = frames[k0][0][0][1]
            frames = frames[k0:]
            achunks = [c for c in achunks if c[0] > cut]
        if not frames:
            raise Fail("no complete frame found")
        nv = len(frames)
        vt = P.trs[P.v]
        plan[P.v] = {"chunks": [(vid[0], 1) for it, vid in frames], "sizes": [vid[1] for it, vid in frames],
                     "durs": [(nv, P.vdelta)],
                     "sync": [k + 1 for k, (it, vid) in enumerate(frames) if vid[2]] if vt.stss is not None else None}
        for j, i in enumerate(P.order):
            plan[i] = {"chunks": [(it[j][1], 1) for it, vid in frames], "sizes": [it[j][2] for it, vid in frames],
                       "durs": [(nv, main_delta(P.trs[i]))]}
        if not piece:
            for i, off, sz in extra:
                tt = P.trs[i]
                plan[i] = {"chunks": [(off, 1)], "const": sz, "count": 1,
                           "durs": [(1, int(round(nv * P.vdelta / P.vts * tt.timescale)))]}
        info["keyframes"] = sum(1 for it, vid in frames if vid[2]); info["junk_bytes"] = junk
        if P.a is not None and achunks:
            split = aac_split(P, src, achunks, os.path.dirname(os.path.abspath(out)))
            ach = []; asizes = []; bad = 0
            for (off, L), fr in zip(achunks, split):
                if not fr:
                    bad += 1; continue
                ach.append([off, len(fr)]); asizes += fr
            info["audio_chunks_unreadable"] = bad
            empty = 0.0; media_time = 0
            if piece and ach:   # keep picture and sound together (see sound_lead)
                lead = sound_lead([vid[0] for it, vid in frames], None, ach, P.vdelta / P.vts, P.adelta / P.ats, P.latency) \
                    - (sound_offset if sound_offset is not None else P.sound_before_picture)
                if lead < 0:
                    skip = int(round(-lead * P.ats)); drop = skip // P.adelta; media_time = skip - drop * P.adelta
                    while drop > 0 and ach:
                        k = min(drop, ach[0][1])
                        ach[0][0] += sum(asizes[:k]); ach[0][1] -= k; asizes = asizes[k:]; drop -= k
                        if ach[0][1] == 0:
                            ach.pop(0)
                else:
                    empty = lead
            if ach:
                plan[P.a] = {"chunks": [tuple(c) for c in ach], "sizes": asizes, "durs": [(len(asizes), P.adelta)],
                             "empty": empty}
                if piece:
                    plan[P.a]["media_time"] = media_time
    else:
        vchunks, vsizes, achunks, bad_audio, boxes = scan_aligned(P, src, start, end, piece)
        if not vchunks:
            raise Fail("no complete ProRes frame found")
        info["boxes_in_data"] = dict(Counter(bt.decode("latin-1") for pos, bt, bs in boxes))
        hv = [(pos, bs) for pos, bt, bs in boxes if bt == b"hoov"]
        if hv and not piece:
            # the file's own crash-recovery index: same recording, so its track descriptions, date, place and the
            # start of sound and picture are the file's own; it is used as the template instead of the reference
            try:
                P2 = Profile(broken, moov=src.get(hv[0][0], hv[0][1]), own=True)
                same = (P2.layout == "aligned" and P2.align == P.align and P2.pr_wh == P.pr_wh and P2.pr_hdr == P.pr_hdr
                        and (P2.a is None) == (P.a is None)
                        and (P2.a is None or (P2.bpf == P.bpf and P2.agran == P.agran)))
                if not same:
                    vchunks, vsizes, achunks, bad_audio, boxes = scan_aligned(P2, src, start, end, piece)
                P = P2; info["template"] = "own crash-recovery index (hoov)"
                own_lead = hoov_edit(P)
            except Fail as e:
                info["hoov_error"] = str(e)
        h = src.get(vchunks[0][0], 24)
        rate = h[21] & 15
        vt = P.trs[P.v]; vts, vdelta = vt.timescale, P.vdelta
        if rate != P.pr_rate and rate in PRORES_RATE:
            vts, vdelta = PRORES_RATE[rate]
            info["frame_rate_from_data"] = "%d/%d" % (vts, vdelta)
        nv = len(vsizes)
        plan[P.v] = {"chunks": vchunks, "sizes": vsizes, "durs": [(nv, vdelta)], "ts": vts,
                     "sync": list(range(1, nv + 1)) if vt.stss is not None else None}
        info["audio_chunks_unreadable"] = bad_audio
        if P.a is not None and achunks:
            at = P.trs[P.a]; ach = [list(c) for c in achunks]; empty = 0.0
            if piece:
                lead = sound_lead([off for off, n in vchunks], [n for off, n in vchunks], ach, vdelta / vts,
                                  P.adelta / P.ats, P.latency) \
                    - (sound_offset if sound_offset is not None else P.sound_before_picture)
                if lead < 0:
                    drop = int(round(-lead * P.ats / P.adelta))
                    while drop > 0 and ach:
                        k = min(drop, ach[0][1])
                        ach[0][0] += k * P.bpf; ach[0][1] -= k; drop -= k
                        if ach[0][1] == 0:
                            ach.pop(0)
                else:
                    empty = lead
                media_time = 0
            elif own_lead is not None:
                d = own_lead[0] - own_lead[1]          # seconds the sound starts before the picture
                media_time = int(round(d * P.ats)) if d >= 0 else 0
                empty = -d if d < 0 else 0.0
            elif sound_offset is not None:
                media_time = int(round(sound_offset * P.ats))
            else:
                media_time = None                      # the reference's offset
            total = sum(n for off, n in ach)
            plan[P.a] = {"chunks": [tuple(c) for c in ach], "const": at.const_size, "count": total,
                         "durs": [(total, P.adelta)], "empty": empty}
            if media_time is not None:
                plan[P.a]["media_time"] = media_time
                info["sound_starts_before_picture_ms"] = round(media_time / P.ats * 1000 - empty * 1000, 2)
        P.vdelta_used, P.vts_used = vdelta, vts
    # what to copy
    offs = []
    for i, pl in plan.items():
        t = P.trs[i]
        if "sizes" in pl:
            si = 0
            for off, n in pl["chunks"]:
                offs.append((off, off + sum(pl["sizes"][si:si + n]))); si += n
        else:
            for off, n in pl["chunks"]:
                offs.append((off, off + n * (t.bytes_per_frame or pl["const"])))
    dstart = min(a for a, b in offs); dend = max(b for a, b in offs)
    if ctime_unix is None and P.own:
        ctime = None                                   # keep the recording's own date from its index
    else:
        if ctime_unix is None:
            ctime_unix = 0 if piece else int(os.stat(broken).st_mtime)
        ctime = ctime_unix + MAC_EPOCH if ctime_unix else 0
    tmp = out + ".part"
    if not piece:
        mpos, mhs = md[0][1], md[0][2]
        msize = dend - mpos
        hdr_at, hdr = None, None
        if mhs == 16:
            hdr_at, hdr = mpos, struct.pack(">I4sQ", 1, b"mdat", msize)
        elif msize <= 0xFFFFFFFF:
            hdr_at, hdr = mpos, struct.pack(">I4s", msize, b"mdat")
        else:
            prev = [x for x in top if x[1] + (x[3] or 0) == mpos and x[3] == 8 and x[0] in (b"wide", b"free", b"skip")]
            if prev:
                hdr_at, hdr = mpos - 8, struct.pack(">I4sQ", 1, b"mdat", dend - (mpos - 8))
        if hdr is None:
            raise Fail("the mdat header cannot hold the size")
        moov, dur = build_moov(P, plan, 0, ctime)
        with open(tmp, "wb") as o:
            copy_range(broken, o, 0, dend)
            o.seek(hdr_at); o.write(hdr); o.seek(0, 2); o.write(moov)
    else:
        hdr = P.ftyp + struct.pack(">I4sQ", 1, b"mdat", 16 + dend - dstart)
        D = len(hdr) - dstart
        moov, dur = build_moov(P, plan, D, ctime)
        with open(tmp, "wb") as o:
            o.write(hdr); copy_range(broken, o, dstart, dend); o.write(moov)
    os.rename(tmp, out)
    info.update(ok=True, frames=len(plan[P.v]["sizes"]), seconds=round(dur, 3), data_from=dstart, data_to=dend,
                input_bytes=size, used_bytes=dend - dstart, output_bytes=os.path.getsize(out),
                audio_frames=(plan[P.a].get("count") or len(plan[P.a].get("sizes", []))) if P.a in plan else 0,
                audio_shift_s=round(plan[P.a].get("empty", 0), 3) if P.a in plan else None,
                tracks=[P.trs[i].fourcc for i in sorted(plan)], took_s=round(time.time() - t0, 1))
    if check:
        r = subprocess.run([FFMPEG, "-v", "error", "-xerror" if False else "-nostdin", "-i", out, "-map", "0:v:0", "-map", "0:a?",
                            "-f", "null", "-"], capture_output=True, text=True)
        errs = [l for l in r.stderr.splitlines() if l.strip()]
        info["decode_errors"] = len(errs); info["decode_error_sample"] = errs[:3]
    return info


def main(argv):
    piece = False; start = 0; ctime = None; check = False; args = []; soff = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--piece":
            piece = True
        elif a == "--start":
            i += 1; start = int(argv[i])
        elif a == "--time":
            i += 1; ctime = int(argv[i])
        elif a == "--check":
            check = True
        elif a == "--sound-offset-ms":
            i += 1; soff = float(argv[i]) / 1000
        else:
            args.append(a)
        i += 1
    if len(args) != 3:
        print(__doc__); return 2
    ref, broken, out = args
    try:
        info = rebuild(ref, broken, out, piece, start, ctime, check, soff)
    except Fail as e:
        print(json.dumps({"ok": False, "error": str(e), "broken": broken}, ensure_ascii=False)); return 1
    info["broken"] = broken; info["out"] = out
    print(json.dumps(info, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
