#!/usr/bin/python3
"""
r3d_finish.py - make a broken classic RED segment (.R3D, 'RED2') open again.  Never touches the source volume: it reads
the surviving part (the mirror file, or a free-space piece) and writes a NEW file under OUT_ROOT.

  r3d_finish.py MIRROR_ROOT OUT_ROOT LOG.jsonl JOB [JOB ...] [--apply]
  JOB = RELPATH            the surviving part is MIRROR_ROOT/RELPATH itself (a cut file)
      | RELPATH::PIECE     the surviving part is the file PIECE (e.g. a free-space piece for a 0-byte mirror file)
      | RELPATH::PIECE::MTIME   (12-07) the same when the mirror has no entry at all for RELPATH (a deleted segment):
                         the new file gets MTIME (unix seconds, from the deleted directory entry) as its access/modify time
      | RELPATH::PIECE::MTIME::LIMIT   (12-07, PIECE and MTIME may be empty) use only the first LIMIT bytes of the
                         surviving part: for a segment whose later clusters hold other data (a record that reaches past
                         LIMIT is treated as lost)

A segment is a chain of records on 4096-byte boundaries: [length][type][the clip's signature, bytes 8..64]...
  RDI = one video frame: u64 time in microseconds at 64, frame number at 76, per-frame metadata (TLVs) from 96 with the
        length at 94 - only the timecodes (keys 10ad, 10ae) and the sensor values (4057) change from frame to frame
  RDA = audio: block number at 76, samples at 96, 24-bit PCM from 128 (zeros = silence)
  RDX 1 / 2 = metadata records
then the index records RII / RIA / RIX 1 / RIX 2 (offset/4096 and length of every record of the type) and the end
record REOF (more segments follow) / REOC (last segment of the clip) / REOB (only segment).  The end record holds the
file size, then per type: index position, the largest record so far in the clip, the count in this segment and the last
number (frame number, audio block number, metadata records so far; audio also the samples in this segment and in the
clip so far); then the clip metadata of the header (without the keys the camera leaves out there) with the last
frame's sensor values and the timecode after the last frame.

What is done per job:
  * every complete record of the surviving part is kept byte for byte at the same position; the frame numbers and
    audio block numbers must run on from the previous segment without a gap;
  * "fill" - when the next segment of the clip is intact: the lost frames, audio blocks and metadata records are
    replaced so that this segment ends exactly where the next one starts: video = copies of the last surviving frame
    (frame number, time and timecode counted on), audio = silence, metadata = copies.  The clip keeps its length,
    timecode and sound sync; the lost seconds show as a still frame without sound;
  * "close" - when there is no intact next segment: the segment ends after the last surviving record and is marked as
    the end of the clip (REOC, or REOB when it is segment 1);
  * fresh index records and a fresh end record.
Self-test first, per job: the same code rebuilds the index and end records of an intact segment (same clip, or the same
card for a one-segment clip) from that segment's own records and must reproduce its bytes exactly.  If not, nothing is
written for the job.

Without --apply: plan and self-test only.  With --apply: written to OUT_ROOT/RELPATH (.partial first; walked again and
checked, then renamed), with the access/modify times of the mirror file.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, json, time, re, argparse, glob, hashlib

PAGE = 4096
DATA = (b"RDI\x01", b"RDA\x01", b"RDX\x01", b"RDX\x02")
IDXT = {b"RDI\x01": b"RII\x01", b"RDA\x01": b"RIA\x01", b"RDX\x01": b"RIX\x01", b"RDX\x02": b"RIX\x02"}
DTYPE_OF_IDX = {v: k for k, v in IDXT.items()}
TAG = {b"RDI\x01": b"rdi\x01", b"RDA\x01": b"rda\x01", b"RDX\x01": b"rdx\x01", b"RDX\x02": b"rdx\x02"}
TYPE_OF_TAG = {v: k for k, v in TAG.items()}
ENDS = (b"REOF", b"REOC", b"REOB")
HDR_BLOCK = {b"rdi\x01": 24, b"rda\x01": 20, b"rdx\x01": 16, b"rdx\x02": 16}
END_BLOCK = {b"rdi\x01": 24, b"rda\x01": 40, b"rdx\x01": 24, b"rdx\x02": 24}
TC_KEYS = (0x10ad, 0x10ae)
SENSOR_KEY = 0x4057
TCRE = re.compile(rb"^\d\d[:;.]\d\d[:;.]\d\d[:;.]\d\d$")


def u16(b, o): return struct.unpack(">H", b[o:o + 2])[0]
def u32(b, o): return struct.unpack(">I", b[o:o + 4])[0]
def u64(b, o): return struct.unpack(">Q", b[o:o + 8])[0]
def pad(x): return -(-x // PAGE) * PAGE


def tlv_list(b, start, length):
    out, o, end = [], start, start + length
    while o < end:
        if o + 4 > end:
            raise ValueError("metadata overrun at %d" % o)
        ln, key = u16(b, o), u16(b, o + 2)
        if ln < 4 or o + ln > end:
            raise ValueError("bad metadata item at %d" % o)
        out.append((key, bytes(b[o + 4:o + ln]), o))
        o += ln
    return out


def tlv_bytes(lst):
    return b"".join(struct.pack(">HH", len(v) + 4, k) + v for k, v in lst)


def tc_add(tc, n, base):
    """timecode bytes 'HH:MM:SS:FF' plus n frames.  ';' = drop frame.  Above 30 fps RED counts the timecode at half
    the rate and tells the two frames of a pair apart by the separators: first 'HH.MM.SS.FF', then 'HH:MM:SS:FF'."""
    s = tc.decode()
    hh, mm, ss, ff = int(s[0:2]), int(s[3:5]), int(s[6:8]), int(s[9:11])
    if base > 30 and base % 2 == 0 and ";" not in s:
        half = base // 2
        c = (((hh * 60 + mm) * 60 + ss) * half + ff) * 2 + (1 if s[2] == ":" else 0) + n
        c %= 24 * 3600 * half * 2
        sep = ":" if c % 2 else "."
        fr = c // 2
        t = fr // half
        return sep.join(("%02d" % (t // 3600), "%02d" % (t // 60 % 60), "%02d" % (t % 60), "%02d" % (fr % half))).encode()
    df = ";" in s
    if df and base in (30, 60):
        d = 2 if base == 30 else 4
        tm = 60 * hh + mm
        fr = ((hh * 60 + mm) * 60 + ss) * base + ff - d * (tm - tm // 10) + n
        per10 = base * 600 - d * 9
        per1 = base * 60 - d
        q, r = divmod(fr, per10)
        fr += d * 9 * q + (d * ((r - d) // per1) if r > d else 0)
    else:
        fr = ((hh * 60 + mm) * 60 + ss) * base + ff + n
    fr %= 24 * 3600 * base
    ff = fr % base; t = fr // base
    return ("%02d:%02d:%02d%s%02d" % (t // 3600, t // 60 % 60, t % 60, ";" if df else ":", ff)).encode()


class Rec:
    __slots__ = ("pos", "ln", "t", "h", "src")

    def __init__(self, pos, ln, t, h, src=None):
        self.pos, self.ln, self.t, self.h, self.src = pos, ln, t, h, src

    @property
    def frame(self): return u32(self.h, 76)
    @property
    def ts(self): return u64(self.h, 64)
    @property
    def aidx(self): return u32(self.h, 76)
    @property
    def samples(self): return u32(self.h, 96)


def header_info(head):
    o, blocks = 68, []
    while bytes(head[o:o + 4]) in HDR_BLOCK:
        blocks.append(bytes(head[o:o + 4])); o += HDR_BLOCK[bytes(head[o:o + 4])]
    metalen = u16(head, o)
    tl = tlv_list(head, o + 2, metalen)
    if blocks[:1] != [b"rdi\x01"]:
        raise ValueError("header without video block")
    den, num = u16(head, 68 + 18), u32(head, 68 + 20)
    return {"blocks": blocks, "tlvs": [(k, v) for k, v, _ in tl], "fps": (num, den),
            "base": int(round(num / float(den))) if den else 0}


def parse_end(b):
    b = bytes(b)
    out = {"raw": b, "type": b[4:8], "size": u64(b, 64), "blocks": {}, "order": []}
    o = 80
    while b[o:o + 4] in END_BLOCK:
        tag = b[o:o + 4]
        idxoff, mx, cnt = struct.unpack(">III", b[o + 4:o + 16])
        blk = {"idxoff": idxoff, "max": mx, "count": cnt, "last": u64(b, o + 16)}
        if tag == b"rda\x01":
            blk["seg_samples"], blk["cum"] = u64(b, o + 24), u64(b, o + 32)
        out["blocks"][tag] = blk; out["order"].append(tag); o += END_BLOCK[tag]
    out["meta_at"] = o
    ml = u16(b, o)
    out["tlvs"] = [(k, v) for k, v, _ in tlv_list(b, o + 2, ml)]
    out["tail"] = b[o + 2 + ml:]
    return out


def end_len(meta_start, metalen):
    """record length rule seen on every camera here (headers and end records): the metadata items, from meta_start,
    are padded with zeros to a multiple of 32 bytes"""
    return meta_start + -(-metalen // 32) * 32


class Seg:
    """walk a segment from the start; limit = bytes that may be used"""

    def __init__(self, path, limit=None):
        self.path = path
        self.f = open(path, "rb")
        self.size = os.fstat(self.f.fileno()).st_size
        self.limit = self.size if limit is None else min(limit, self.size)
        h = self.rd(0, PAGE)
        if h[4:8] != b"RED2":
            raise ValueError("not a RED2 segment: %s" % path)
        self.hl = u32(h, 0); self.head = h[:self.hl]; self.sig = h[8:64]
        self.hi = header_info(self.head)
        self.recs, self.idx, self.end, self.stop, self.idx_order = [], {}, None, None, []
        pos = pad(self.hl)
        if any(self.rd(self.hl, pos - self.hl)):
            self.stop = "header padding not zero"; return
        lastf = lasta = None
        while True:
            if pos + 128 > self.limit:
                self.stop = ("no end record; usable data ends at %d" % self.limit); break
            h = self.rd(pos, 128)
            ln, t = u32(h, 0), h[4:8]
            if h[8:64] != self.sig:
                self.stop = "no record header at %d" % pos; break
            if ln < 64 or ln > (256 << 20):
                self.stop = "bad record length at %d" % pos; break
            if pos + ln > self.limit:
                self.stop = "record %s at %d is cut (needs %d, have %d)" % (t, pos, pos + ln, self.limit); break
            if t in DATA:
                if self.idx:
                    self.stop = "data record after index records at %d" % pos; break
                r = Rec(pos, ln, t, h)
                if t == b"RDI\x01":
                    if lastf is not None and r.frame != lastf + 1:
                        self.stop = "frame number jumps %d -> %d at %d" % (lastf, r.frame, pos); break
                    lastf = r.frame
                if t == b"RDA\x01":
                    if lasta is not None and r.aidx != lasta + 1:
                        self.stop = "audio block number jumps %d -> %d at %d" % (lasta, r.aidx, pos); break
                    lasta = r.aidx
                nxt = pad(pos + ln)
                if nxt > pos + ln and nxt <= self.limit and any(self.rd(pos + ln, nxt - pos - ln)):
                    self.stop = "padding not zero after the record at %d" % pos; break
                self.recs.append(r)
            elif t in DTYPE_OF_IDX:
                self.idx[t] = (pos, ln); self.idx_order.append(t)
            elif t in ENDS:
                self.end = (pos, ln, t); break
            else:
                self.stop = "unknown record type %r at %d" % (t, pos); break
            pos = pad(pos + ln)

    def rd(self, off, n):
        self.f.seek(off)
        return self.f.read(n)

    def record(self, r):
        return self.rd(r.pos, r.ln)

    def first(self, t):
        return next((r for r in self.recs if r.t == t), None)

    def last(self, t):
        return next((r for r in reversed(self.recs) if r.t == t), None)

    def intact(self):
        """end record present and every index lists exactly the walked records"""
        if self.end is None or self.stop:
            return False
        for it, (p, ln) in self.idx.items():
            b = self.rd(p, ln)
            ents = [struct.unpack(">II", b[68 + 8 * i:76 + 8 * i]) for i in range((ln - 68) // 8)]
            want = [(r.pos // PAGE, r.ln) for r in self.recs if r.t == DTYPE_OF_IDX[it]]
            if ents != want or 68 + 8 * len(ents) != ln:
                return False
        return self.end[1] < PAGE and self.end[0] + PAGE == self.size

    def end_parsed(self):
        return parse_end(self.rd(self.end[0], self.end[1]))

    def frame_tlvs(self, r):
        b = self.rd(r.pos, min(r.ln, 1 << 16))
        return {k: v for k, v, _ in tlv_list(b, 96, u16(b, 94))}


def layout(Y, blocks=None):
    """what is copied from an intact segment Y of the same camera: index record heads, end record layout, dropped keys.
    blocks = the record types of the clip being built (from its header); types Y has and the clip has not are left out"""
    E = Y.end_parsed()
    if len(E["raw"]) != end_len(E["meta_at"] + 2, u16(E["raw"], E["meta_at"])) or any(E["tail"]):
        raise ValueError("end record of %s does not follow the length rule" % Y.path)
    hk = [k for k, _ in Y.hi["tlvs"]]; ek = [k for k, _ in E["tlvs"]]
    drop = set(hk) - set(ek)
    if [k for k in hk if k not in drop] != ek:
        raise ValueError("end record metadata of %s is not the header's in the same order" % Y.path)
    lay = {"index_types": list(Y.idx_order), "index_head": {it: Y.rd(p, 68) for it, (p, _) in Y.idx.items()},
           "end": E, "drop": drop, "from": Y.path}
    if blocks is not None and list(blocks) != E["order"]:
        if set(blocks) - set(E["order"]):
            raise ValueError("layout %s lacks record types %s" % (Y.path, set(blocks) - set(E["order"])))
        lay["end"] = dict(E, order=[t for t in E["order"] if t in blocks])
        lay["index_types"] = [it for it in lay["index_types"] if TAG[DTYPE_OF_IDX[it]] in blocks]
        lay["from"] += " (without %s)" % ",".join(t.decode("latin1") for t in E["order"] if t not in blocks)
    return lay


def build_tail(recs, S_head, S_hi, sig, prev_end, lay, etype, last_tlvs, start):
    """index records + end record for the data records recs (file order), starting at file offset start"""
    out = bytearray(); pos = start; idxpos = {}
    for it in lay["index_types"]:
        dt = DTYPE_OF_IDX[it]
        b = bytearray(lay["index_head"][it]); b[4:8] = it; b[8:64] = sig
        for r in recs:
            if r.t == dt:
                b += struct.pack(">II", r.pos // PAGE, r.ln)
        b[0:4] = struct.pack(">I", len(b))
        idxpos[dt] = pos
        out += b + bytes(pad(len(b)) - len(b)); pos += pad(len(b))
    present = set(r.t for r in recs)
    if present - set(DTYPE_OF_IDX[it] for it in lay["index_types"]):
        raise ValueError("record types without an index in the layout: %s" % present)
    E = lay["end"]
    e = bytearray(E["raw"][:80]); e[4:8] = etype; e[8:64] = sig
    e[64:72] = struct.pack(">Q", pos + PAGE); e[76:80] = S_head[64:68]
    fields = {}
    for tag in E["order"]:
        dt = TYPE_OF_TAG[tag]
        rs = [r for r in recs if r.t == dt]
        pv = prev_end["blocks"].get(tag) if prev_end else None
        mx = max([r.ln for r in rs] + [pv["max"] if pv else 0])
        cnt = len(rs)
        if dt == b"RDI\x01":
            last = rs[-1].frame if rs else (pv["last"] if pv else 0)
        elif dt == b"RDA\x01":
            last = rs[-1].aidx if rs else (pv["last"] if pv else 0)
        else:
            last = (pv["last"] if pv else 0) + cnt
        e += tag + struct.pack(">IIIQ", idxpos[dt] // PAGE, mx, cnt, last)
        fields[tag.decode("latin1")] = {"max": mx, "count": cnt, "last": last}
        if dt == b"RDA\x01":
            ss = sum(r.samples for r in rs); cum = (pv["cum"] if pv else 0) + ss
            e += struct.pack(">QQ", ss, cum)
            fields[tag.decode("latin1")].update(seg_samples=ss, cum=cum)
    meta = []
    for k, v in S_hi["tlvs"]:
        if k in lay["drop"]:
            continue
        if k in TC_KEYS and k in last_tlvs and TCRE.match(last_tlvs[k]):
            v = tc_add(last_tlvs[k], 1, S_hi["base"])
        elif k in last_tlvs:
            v = last_tlvs[k]          # values that change per frame (sensor, lens): the last frame's
        meta.append((k, v))
    mb = tlv_bytes(meta)
    ma = len(e)
    e += struct.pack(">H", len(mb)) + mb
    L = end_len(ma + 2, len(mb))
    e += bytes(L - len(e)); e[0:4] = struct.pack(">I", L)
    out += e + bytes(PAGE - len(e))
    return bytes(out), fields


def intact_seg(path):
    if not os.path.exists(path) or os.path.getsize(path) < PAGE:
        return None
    try:
        s = Seg(path)
    except ValueError:
        return None
    return s if s.intact() else None


def seg_path(clipdir, name, n):
    return os.path.join(clipdir, "%s_%03d.R3D" % (name, n))


def selftest(T, P, Y):
    """rebuild T's index + end records; P = T's previous segment (or None), Y = layout source"""
    lay = layout(Y, T.hi["blocks"])
    start = min(p for p, _ in T.idx.values())
    last = T.last(b"RDI\x01")
    got, _ = build_tail(T.recs, T.head, T.hi, T.sig, P.end_parsed() if P else None, lay, T.end[2],
                        T.frame_tlvs(last), start)
    want = T.rd(start, T.size - start)
    if got == want:
        return {"ok": True, "segment": T.path, "prev": P.path if P else None, "layout": Y.path}
    d = next(i for i in range(min(len(got), len(want))) if got[i] != want[i]) if got[:len(want)] != want[:len(got)] \
        else min(len(got), len(want))
    return {"ok": False, "segment": T.path, "first_difference_at": start + d, "got": got[d:d + 16].hex(),
            "want": want[d:d + 16].hex(), "len_got": len(got), "len_want": len(want)}


def card_neighbours(clipdir):
    """intact one-segment clips (REOB) on the same card, nearest first"""
    rdm = os.path.dirname(clipdir)
    out = []
    for d in sorted(glob.glob(os.path.join(rdm, "*.RDC"))):
        if os.path.realpath(d) == os.path.realpath(clipdir):
            continue
        segs = sorted(glob.glob(os.path.join(d, "*_[0-9][0-9][0-9].R3D")))
        if len(segs) == 1:
            s = intact_seg(segs[0])
            if s and s.end[2] == b"REOB":
                out.append(s)
    return out


def find_tests(clipdir, name, n):
    """[(T, TP, Y)]: T an intact segment, TP its intact predecessor (None for segment 1), Y another intact segment of
    the clip for the layout (T itself if there is none)"""
    nums = sorted(int(re.search(r"_(\d{3})\.R3D$", x).group(1))
                  for x in glob.glob(os.path.join(clipdir, glob.escape(name) + "_[0-9][0-9][0-9].R3D")))
    cache = {}

    def seg(k):
        if k not in cache:
            cache[k] = intact_seg(seg_path(clipdir, name, k)) if k in nums else None
        return cache[k]
    order = []
    for d in range(1, len(nums) + 2):
        order += [n - d, n + d]
    tests = []
    for k in order:
        if k < 1 or k == n or seg(k) is None:
            continue
        if k > 1 and (k - 1 == n or seg(k - 1) is None):
            continue
        # (12-07) a segment 1 is no layout model for later segments: on some cards (A002_07198O, A026) the headers of
        # segments 2+ carry key 0x803a, which no end record repeats, while segment 1 has no such key
        Y = next((seg(j) for j in (k + 1, k - 1, k + 2, k - 2) if j >= 1 and j != n and (k == 1 or j >= 2)
                  and seg(j) is not None), None) or seg(k)
        tests.append((seg(k), seg(k - 1) if k > 1 else None, Y))
        break
    if n == 1 or not tests:
        # the no-previous-segment path: an intact segment 1 of this card
        for d in sorted(glob.glob(os.path.join(os.path.dirname(clipdir), "*.RDC"))):
            if os.path.realpath(d) == os.path.realpath(clipdir):
                continue
            segs = sorted(glob.glob(os.path.join(d, "*_[0-9][0-9][0-9].R3D")))
            if not segs or not segs[0].endswith("_001.R3D"):
                continue
            T = intact_seg(segs[0])
            if T is None:
                continue
            Y = intact_seg(segs[1]) if len(segs) > 1 else None
            tests.append((T, None, Y or T))
            break
    return tests


def find_same_types(MIR, blocks):
    """an intact segment 1 anywhere in the mirror whose clip has exactly these record types (for clips without sound)"""
    for top in sorted(os.listdir(MIR)):
        if top.startswith((".", "_")):
            continue
        for rdc in sorted(glob.glob(os.path.join(MIR, top, "*.RDC")) + glob.glob(os.path.join(MIR, top, "*", "*.RDC"))):
            segs = sorted(glob.glob(os.path.join(rdc, "*_001.R3D")))
            if not segs:
                continue
            try:
                with open(segs[0], "rb") as f:
                    h = f.read(PAGE)
                if h[4:8] != b"RED2" or header_info(h[:u32(h, 0)])["blocks"] != blocks:
                    continue
            except (ValueError, OSError, struct.error):
                continue
            T = intact_seg(segs[0])
            if T is not None:
                return T
    return None


def plan_job(MIR, job):
    rel, _, piece = job.partition("::")
    piece, _, mtime = piece.partition("::")
    mtime, _, limit = mtime.partition("::")
    limit = int(limit) if limit else None
    mpath = os.path.join(MIR, rel)
    if mtime and os.path.lexists(mpath):
        raise ValueError("MTIME is only for a segment the mirror has no entry for, but %s exists" % mpath)
    if not mtime and not os.path.exists(mpath):
        raise ValueError("the mirror has no %s - give the deleted entry's MTIME as RELPATH::PIECE::MTIME" % rel)
    clipdir = os.path.dirname(mpath)
    m = re.match(r"(.+)_(\d{3})\.R3D$", os.path.basename(mpath))
    name, n = m.group(1), int(m.group(2))
    src = piece or mpath
    S = Seg(src, limit)
    J = {"rel": rel, "src": src, "src_bytes": S.size, "segment": n}
    if limit is not None:
        J["limit"] = limit
    recs = list(S.recs)
    J["walk_stop"] = S.stop
    if S.end is not None:
        raise ValueError("%s already has an end record - nothing to do" % src)
    if S.first(b"RDI\x01") is None:
        raise ValueError("no complete video frame in %s" % src)
    P = intact_seg(seg_path(clipdir, name, n - 1)) if n > 1 else None
    if n > 1 and P is None:
        raise ValueError("previous segment %03d is not intact" % (n - 1))
    if P is not None and P.sig != S.sig:
        raise ValueError("previous segment has another clip signature")
    Npath = seg_path(clipdir, name, n + 1)
    Nx = intact_seg(Npath)
    if Nx is None and os.path.exists(Npath) and os.path.getsize(Npath) > 0:
        raise ValueError("next segment %03d exists but is not intact" % (n + 1))
    if Nx is not None and Nx.sig != S.sig:
        raise ValueError("next segment has another clip signature")
    prev_end = P.end_parsed() if P else None
    fr = [r for r in recs if r.t == b"RDI\x01"]
    au = [r for r in recs if r.t == b"RDA\x01"]
    if prev_end:
        pb = prev_end["blocks"]
        if fr[0].frame != pb[b"rdi\x01"]["last"] + 1:
            raise ValueError("first frame %d does not follow the previous segment's %d" % (fr[0].frame, pb[b"rdi\x01"]["last"]))
        if au and b"rda\x01" in pb and au[0].aidx != pb[b"rda\x01"]["last"] + 1:
            raise ValueError("first audio block %d does not follow %d" % (au[0].aidx, pb[b"rda\x01"]["last"]))
    J.update(kept_records=len(recs), kept_frames=len(fr), frames="%d-%d" % (fr[0].frame, fr[-1].frame),
             kept_end=recs[-1].pos + recs[-1].ln, fps="%d/%d" % S.hi["fps"])
    # self-tests: rebuild intact segments' tails with the same code (a pair k-1/k of this clip; for segment 1 also an
    # intact segment 1 on the same card), then the layout for the build: the next segment, else the previous one
    tests = find_tests(clipdir, name, n)
    if tests and tests[0][0].hi["blocks"] != S.hi["blocks"]:
        alt = find_same_types(MIR, S.hi["blocks"])
        if alt is None:
            raise ValueError("no intact clip with the record types %s to self-test the layout" % S.hi["blocks"])
        tests.append((alt, None, tests[0][2]))
    if not tests:
        raise ValueError("no intact segment to self-test against")
    J["selftest"] = [selftest(T, TP, Y) for T, TP, Y in tests]
    if not all(t["ok"] for t in J["selftest"]):
        return J, None
    Y = Nx or P or tests[0][2]
    lay = layout(Y, S.hi["blocks"])
    if [TAG[t] for t in DATA if TAG[t] in S.hi["blocks"]] != [x for x in lay["end"]["order"]] or \
            [TAG[t] for t in DATA if TAG[t] in S.hi["blocks"]] != [x for x in S.hi["blocks"]]:
        raise ValueError("record types of this clip %s do not match the layout %s" % (S.hi["blocks"], lay["end"]["order"]))
    J["layout_from"] = lay["from"]
    fill = []
    if Nx is not None:
        ne = Nx.end_parsed(); nb_ = ne["blocks"]
        nF = Nx.first(b"RDI\x01").frame - 1 - fr[-1].frame
        if b"rda\x01" in nb_:
            nxa = Nx.first(b"RDA\x01")
            first_a = nxa.aidx if nxa else nb_[b"rda\x01"]["last"] - nb_[b"rda\x01"]["count"] + 1
            last_a = au[-1].aidx if au else (prev_end["blocks"][b"rda\x01"]["last"] if prev_end else 0)
            nA = first_a - 1 - last_a
        else:
            nA = 0
        nX = {}
        for t in (b"RDX\x01", b"RDX\x02"):
            tag = TAG[t]
            if tag in nb_:
                want_last = nb_[tag]["last"] - nb_[tag]["count"]
                have = (prev_end["blocks"][tag]["last"] if prev_end else 0) + sum(1 for r in recs if r.t == t)
                nX[t] = want_last - have
        if nF < 0 or nA < 0 or any(v < 0 for v in nX.values()):
            raise ValueError("surviving part has more records than fit before the next segment (%d %d %s)" % (nF, nA, nX))
        J.update(mode="fill", end_type="REOF", fill_frames=nF, fill_audio=nA,
                 fill_meta={k.decode("latin1"): v for k, v in nX.items()},
                 next_first_frame=Nx.first(b"RDI\x01").frame)
        # templates
        def tmpl(t):
            r = S.last(t)
            if r is not None:
                return S.record(r), "surviving part"
            if P is not None and P.last(t) is not None:
                return P.record(P.last(t)), "previous segment"
            return Nx.record(Nx.first(t)), "next segment"
        T_rdi = S.record(fr[-1])
        last_tlvs = S.frame_tlvs(fr[-1])
        nfirst = Nx.first(b"RDI\x01")
        ts0, ts1 = fr[-1].ts, nfirst.ts
        base = S.hi["base"]
        mlen = u16(T_rdi, 94)
        tl = tlv_list(T_rdi, 96, mlen)
        tcpos = {k: (o, v) for k, v, o in tl if k in TC_KEYS and TCRE.match(v)}
        ntl = Nx.frame_tlvs(nfirst)
        J["timecode_check"] = {}
        for k, (o, v) in tcpos.items():
            J["timecode_check"]["%04x" % k] = {"last_kept": v.decode(), "computed_next": tc_add(v, nF + 1, base).decode(),
                                              "next_segment": ntl.get(k, b"").decode("latin1")}
        cum_have = (prev_end["blocks"][b"rda\x01"]["cum"] if prev_end and b"rda\x01" in prev_end["blocks"] else 0) \
            + sum(r.samples for r in au)
        if nA:
            T_rda, rda_from = tmpl(b"RDA\x01")
            cum_want = nb_[b"rda\x01"]["cum"] - nb_[b"rda\x01"]["seg_samples"]
            if cum_have + nA * u32(T_rda, 96) != cum_want:
                raise ValueError("audio samples would not meet the next segment (%d + %d x %d != %d)"
                                 % (cum_have, nA, u32(T_rda, 96), cum_want))
            J["audio_template"] = rda_from
        tx = {}
        for t, k in nX.items():
            if k:
                tx[t], fromw = tmpl(t)
                J["meta_template_" + t.decode("latin1")] = fromw
        # filler records (in time order: audio / metadata spread evenly over the frames)
        seq = []
        cnt = {b"RDA\x01": 0, b"RDX\x01": 0, b"RDX\x02": 0}
        want = {b"RDA\x01": nA, b"RDX\x01": nX.get(b"RDX\x01", 0), b"RDX\x02": nX.get(b"RDX\x02", 0)}
        for i in range(1, nF + 1):
            seq.append((b"RDI\x01", i))
            for t in (b"RDA\x01", b"RDX\x01", b"RDX\x02"):
                while cnt[t] < (want[t] * i) // nF:
                    cnt[t] += 1; seq.append((t, cnt[t]))
        for t in (b"RDA\x01", b"RDX\x01", b"RDX\x02"):
            while cnt[t] < want[t]:
                cnt[t] += 1; seq.append((t, cnt[t]))
        last_a = au[-1].aidx if au else (prev_end["blocks"][b"rda\x01"]["last"] if prev_end and b"rda\x01" in prev_end["blocks"] else 0)

        def make(t, i):
            if t == b"RDI\x01":
                b = bytearray(T_rdi)
                b[64:72] = struct.pack(">Q", ts0 + ((ts1 - ts0) * i + (nF + 1) // 2) // (nF + 1))
                b[76:80] = struct.pack(">I", fr[-1].frame + i)
                for k, (o, v) in tcpos.items():
                    nv = tc_add(v, i, base)
                    b[o + 4:o + 4 + len(nv)] = nv
                return bytes(b)
            if t == b"RDA\x01":
                b = bytearray(len(T_rda)); b[:128] = T_rda[:128]
                b[76:80] = struct.pack(">I", last_a + i)
                return bytes(b)
            return tx[t]
        fill = (seq, make)
        end_tlvs = dict(last_tlvs)
        for k, (o, v) in tcpos.items():
            end_tlvs[k] = tc_add(v, nF, base)
    else:
        J.update(mode="close", end_type="REOC" if n > 1 else "REOB")
        end_tlvs = S.frame_tlvs(fr[-1])
    return J, {"S": S, "recs": recs, "prev_end": prev_end, "lay": lay, "fill": fill, "mpath": mpath,
               "last_tlvs": end_tlvs, "mtime": int(mtime) if mtime else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mirror"); ap.add_argument("out"); ap.add_argument("log"); ap.add_argument("jobs", nargs="+")
    ap.add_argument("--apply", action="store_true")
    A = ap.parse_args()
    MIR, OUT = os.path.realpath(A.mirror), os.path.realpath(A.out)
    for p in (OUT, os.path.realpath(A.log)):
        if RP.on_source(p):
            sys.exit("refusing: %s is on the source volume" % p)
    logf = open(A.log, "a")
    for job in A.jobs:
        t0 = time.time()
        try:
            J, W = plan_job(MIR, job)
        except Exception as ex:
            J, W = {"job": job, "error": str(ex)}, None
        J["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
        if W is not None and A.apply:
            try:
                J.update(write(W, OUT, J))
            except Exception as ex:
                J["error"] = "write: %s" % ex
        J["seconds"] = round(time.time() - t0, 1)
        logf.write(json.dumps(J, ensure_ascii=False) + "\n"); logf.flush()
        print(json.dumps(J, ensure_ascii=False))


def write(W, OUT, J):
    S, recs, lay, fill, mpath = W["S"], W["recs"], W["lay"], W["fill"], W["mpath"]
    dst = os.path.join(OUT, J["rel"]); tmp = dst + ".partial"
    if os.path.exists(dst):
        raise ValueError("output exists already: %s" % dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    kept_end = recs[-1].pos + recs[-1].ln
    allrecs = list(recs)
    h = hashlib.sha256()
    with open(tmp, "wb") as o:
        S.f.seek(0); left = kept_end
        while left:
            b = S.f.read(min(left, 64 << 20))
            if not b:
                raise ValueError("short read")
            o.write(b); h.update(b); left -= len(b)
        pos = pad(kept_end); o.write(bytes(pos - kept_end))
        if fill:
            seq, make = fill
            for t, i in seq:
                b = make(t, i)
                allrecs.append(Rec(pos, len(b), t, b[:128]))
                o.write(b); o.write(bytes(pad(len(b)) - len(b))); pos += pad(len(b))
        tail, fields = build_tail(allrecs, S.head, S.hi, S.sig, W["prev_end"], lay, J["end_type"].encode(),
                                  W["last_tlvs"], pos)
        o.write(tail)
        o.flush(); os.fsync(o.fileno())
    # walk the new file again
    N = Seg(tmp)
    if not N.intact():
        raise ValueError("new file does not walk clean: %s" % N.stop)
    nf = [r for r in N.recs if r.t == b"RDI\x01"]
    res = {"out": dst, "out_bytes": N.size, "out_frames": len(nf), "out_frame_range": "%d-%d" % (nf[0].frame, nf[-1].frame),
           "end_fields": fields, "kept_prefix_sha256": h.hexdigest(), "kept_end": kept_end}
    if J["mode"] == "fill" and nf[-1].frame + 1 != J["next_first_frame"]:
        raise ValueError("new file does not end right before the next segment")
    if W.get("mtime") is not None:
        times = (W["mtime"] * 10 ** 9, W["mtime"] * 10 ** 9)
    else:
        st = os.stat(mpath); times = (st.st_atime_ns, st.st_mtime_ns)
    os.rename(tmp, dst)
    os.utime(dst, ns=times)
    return res


if __name__ == "__main__":
    main()
