#!/usr/bin/python3
"""
carvelib.py - building blocks for recovering files from unallocated exFAT space.

  signature(d)     what kind of file starts with these bytes (a file always starts on a cluster boundary)
  walkers          follow a file's own structure to find where it really ends
                   (ISO-BMFF boxes, RED R3D chunks, RIFF, JPEG, PNG, AppleDouble, RAF, TIFF, text)
  Carver.span()    walk a range of clusters, cut it into files and hand them to sinks

Nothing in here touches the source except through  source.read(cluster, count) -> bytes.
"""
import re, struct, hashlib

# ------------------------------------------------------------------------------------------------ signatures
BRAND_EXT = {b"crx ": "cr3", b"qt  ": "mov", b"heic": "heic", b"heix": "heic", b"mif1": "heic", b"msf1": "heic",
             b"hevc": "heic", b"avif": "avif", b"M4A ": "m4a", b"M4V ": "m4v", b"3gp4": "3gp", b"3gp5": "3gp"}
QT_TOP = (b"moov", b"mdat", b"wide", b"free", b"skip", b"pnot")
MOOV_KIDS = (b"mvhd", b"cmov", b"udta", b"meta", b"iods", b"trak", b"free")
RIFF_EXT = {b"WAVE": "wav", b"AVI ": "avi", b"WEBP": "webp"}
_TEXT_OK = bytes(range(32, 127)) + b"\t\r\n"


def signature(d):
    """d: the first bytes (>= 512) of a cluster.  -> (type, ext, info) or None"""
    b = bytes(d[:96])
    t = b[4:8]
    if t == b"ftyp":
        size = int.from_bytes(b[:4], "big"); brand = b[8:12]
        if 12 <= size <= 1024 and all(32 <= x < 127 for x in brand):
            return ("isobmff", BRAND_EXT.get(brand, "mp4"), brand.decode("latin-1").strip())
    if t in (b"RED2", b"RED1"):
        if 64 <= int.from_bytes(b[:4], "big") <= 65536:
            return ("r3d", "R3D", t.decode())
    if b[:3] == b"\xff\xd8\xff":
        m = b[3]
        if (m == 0xE0 and b[6:10] == b"JFIF") or (m == 0xE1 and b[6:10] in (b"Exif", b"http")) or \
                m in (0xDB, 0xE2, 0xED, 0xEE, 0xFE, 0xC0, 0xC4, 0xEC, 0xE8):
            return ("jpeg", "jpg", "")
    if b[:4] in (b"RIFF", b"RF64", b"BW64") and b[8:12] in RIFF_EXT:
        return ("riff", RIFF_EXT[b[8:12]], b[:4].decode())
    if b[:4] == b"II*\x00" or b[:4] == b"MM\x00*":
        off = int.from_bytes(b[4:8], "little" if b[0] == 0x49 else "big")
        if 8 <= off < (1 << 20):
            return ("tiff", "tif", "")
    if b[:15] == b"FUJIFILMCCD-RAW":
        return ("raf", "raf", "")
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return ("png", "png", "")
    if b[:8] == b"\x00\x05\x16\x07\x00\x02\x00\x00":
        return ("appledouble", "appledouble", "")
    if b[:5] == b"<?xml" or b[:8] == b"\xef\xbb\xbf<?xml" or b[:10] == b"<x:xmpmeta" or b[:9] == b"<?xpacket":
        return ("xml", "xml", "")
    if b[:8] == b"\x00\x00\x00\x01Bud1":
        return ("dsstore", "DS_Store", "")
    if t in QT_TOP:
        size = int.from_bytes(b[:4], "big")
        if t == b"wide" and size == 8 and b[12:16] == b"mdat":
            return ("qt", "mov", "wide")
        if t == b"moov" and 100 <= size < (1 << 28) and b[12:16] in MOOV_KIDS:
            return ("qt", "mov", "moov")
        if t in (b"free", b"skip") and 8 <= size <= 80 and bytes(d[size + 4: size + 8]) in (b"mdat", b"moov", b"wide"):
            return ("qt", "mov", t.decode())
        if t == b"mdat" and size == 1 and 16 < int.from_bytes(b[8:16], "big") < (1 << 44):
            return ("qt", "mov", "mdat64")
    if b[:4] == b"8BPS" and b[4:6] in (b"\x00\x01", b"\x00\x02"):
        return ("psd", "psd", "")
    if b[:4] == b"PK\x03\x04":
        return ("zip", "zip", "")
    if b[:5] == b"%PDF-":
        return ("pdf", "pdf", "")
    if b[:8] == b"bplist00":
        return ("bplist", "plist", "")
    if b[:16] == b"SQLite format 3\x00":
        return ("sqlite", "sqlite", "")
    if b[:8] == b"\x06\x0e\x2b\x34\x02\x05\x01\x01":
        return ("mxf", "mxf", "")
    if b[0] in (0x85, 0x05) and b[32] in (0xC0, 0x40) and b[64] in (0xC1, 0x41) and 2 <= b[1] <= 18 and b[1] == 1 + -(-b[35] // 15):
        return ("exfatdir", "exfatdir", "")
    return None


def looks_like_text(d):
    b = bytes(d[:512])
    if not b or b[0] == 0:
        return False
    b = b.split(b"\0", 1)[0]
    if len(b) < 16:
        return False
    try:
        b.decode("utf-8")
    except UnicodeDecodeError:
        try:
            b[:-3].decode("utf-8")
        except UnicodeDecodeError:
            return False
    return len(b.translate(None, _TEXT_OK)) <= len(b) * 0.3 and sum(1 for x in b if x < 32 and x not in (9, 10, 13)) == 0


# ------------------------------------------------------------------------------------------------ walkers
class Walker:
    """feed(off, buf) receives consecutive pieces of the file (off = file offset of buf[0]).
       end       exact length of the file, once known
       broken    offset at which the structure stopped making sense (the file goes on as "open ended")
       soft_end  the file is at least this long; after that it is open ended
       limit     feed at most this many bytes per call (None = any amount)"""
    limit = None

    def __init__(self, cs):
        self.cs = cs; self.end = None; self.broken = None; self.soft_end = None; self.open_ended = False
        self.notes = []; self.hint = ""; self._carry = b""; self._carry_off = 0

    def active(self):
        return self.end is None and self.broken is None and not self.open_ended

    def _get(self, off, buf, pos, n):
        """bytes [pos, pos+n) of the file, or None if they are not all here yet"""
        if self._carry:
            if self._carry_off + len(self._carry) == off and self._carry_off == pos:
                need = n - len(self._carry)
                if len(buf) >= need:
                    r = self._carry + bytes(buf[:need]); self._carry = b""
                    return r
                self._carry += bytes(buf); return None
            self._carry = b""
        end = off + len(buf)
        if pos < off:
            return None
        if pos + n <= end:
            return bytes(buf[pos - off: pos - off + n])
        if pos < end:
            self._carry = bytes(buf[pos - off:]); self._carry_off = pos
        return None

    def feed(self, off, buf):
        raise NotImplementedError


TOP_BOXES = {b"ftyp", b"moov", b"mdat", b"free", b"skip", b"wide", b"uuid", b"meta", b"moof", b"mfra", b"styp", b"sidx",
             b"ssix", b"prft", b"pnot", b"PICT", b"udta", b"junk", b"pdin", b"emsg", b"bloc", b"IDIT", b"thum", b"prfl", b"cmov"}


def _boxtype_ok(t, size):
    """top-level box: a known type, or an unknown lower-case fourcc of modest size"""
    if t in TOP_BOXES:
        return True
    return size < (64 << 20) and all(48 <= c <= 57 or 97 <= c <= 122 for c in t)


class BoxWalker(Walker):
    """ISO base media / QuickTime: a file is a sequence of [size][type] boxes."""

    def __init__(self, cs):
        super().__init__(cs); self.next = 0; self.boxes = []

    def feed(self, off, buf):
        end = off + len(buf)
        while self.active():
            if self.next >= end and not self._carry:
                return
            if self.next and self.next % self.cs == 0:
                # a box that starts exactly on a cluster boundary could just as well be the first bytes of the next file
                g = self._get(off, buf, self.next, 512)
                if g is None:
                    return
                sg = signature(g)
                if sg is not None and sg[0] != "qt":
                    self.end = self.next
                    return
                h = g[:16]
            else:
                h = self._get(off, buf, self.next, 16)
                if h is None:
                    return
            size = int.from_bytes(h[:4], "big"); typ = h[4:8]; hdr = 8
            if size == 1:
                size = int.from_bytes(h[8:16], "big"); hdr = 16
            if not _boxtype_ok(typ, size) or (size != 0 and size < hdr) or size >= (1 << 46) or (typ == b"ftyp" and self.next > 0):
                self.end = self.next           # previous box was the last one
                return
            self.boxes.append((typ.decode("latin-1"), size))
            if size == 0:
                self.open_ended = True; self.notes.append("last box runs to end of file"); return
            self.next += size

    def summary(self):
        return ",".join(f"{t}:{s}" for t, s in self.boxes[:12])

    def index_note(self):
        """'' when the file has both its index and its media data, otherwise what is missing"""
        k = {t for t, _ in self.boxes}
        if not (k & {"moov", "moof", "meta"}):
            return "no index (moov) box: the end of this file is missing"
        if not ((k & {"mdat", "moof"}) or ("meta" in k and "moov" not in k)):
            return "index (moov) only, no media data: this is the end of another file"
        return ""


class R3DWalker(Walker):
    """RED R3D (RED2): chunks [size BE][3-letter tag + version] that start on 4096-byte boundaries, last one REOF."""
    NAME = re.compile(rb"[A-Z]\d{3}_[A-Z]\d{3}_[0-9A-Z]{6}_\d{3}\.R3D")

    def __init__(self, cs):
        super().__init__(cs); self.next = 0; self.chunks = 0

    def feed(self, off, buf):
        if off == 0:
            m = self.NAME.search(bytes(buf[:16384]))
            if m:
                self.hint = m.group().decode()
        end = off + len(buf)
        while self.active():
            if self.next >= end and not self._carry:
                return
            h = self._get(off, buf, self.next, 8)
            if h is None:
                return
            size = int.from_bytes(h[:4], "big"); tag = h[4:8]
            if not (tag[0] == 0x52 and tag[1:3].isalnum() and 8 <= size < (1 << 30)):
                self.broken = self.next; self.notes.append(f"r3d chunk chain lost at {self.next} after {self.chunks} chunks")
                return
            self.chunks += 1
            nxt = (self.next + size + 4095) & ~4095
            if tag == b"REOF":
                self.end = nxt; return
            self.next = nxt


class RiffWalker(Walker):
    def feed(self, off, buf):
        if off != 0:
            return
        b = bytes(buf[:64])
        size = struct.unpack_from("<I", b, 4)[0]
        if b[:4] in (b"RF64", b"BW64"):
            if b[12:16] == b"ds64":
                self.end = 8 + struct.unpack_from("<Q", b, 20)[0]
            else:
                self.open_ended = True
        elif size in (0, 0xFFFFFFFF):
            self.open_ended = True; self.notes.append("RIFF size not finalised")
        else:
            self.end = 8 + size + (size & 1)
        if self.end is not None and self.end < 44:
            self.end = None; self.broken = 0


class PngWalker(Walker):
    def __init__(self, cs):
        super().__init__(cs); self.next = 8

    def feed(self, off, buf):
        end = off + len(buf)
        while self.active():
            if self.next >= end and not self._carry:
                return
            h = self._get(off, buf, self.next, 8)
            if h is None:
                return
            ln = int.from_bytes(h[:4], "big"); typ = h[4:8]
            if not typ.isalpha() or ln > (1 << 31):
                self.broken = self.next; return
            self.next += 12 + ln
            if typ == b"IEND":
                self.end = self.next


class AppleDoubleWalker(Walker):
    def feed(self, off, buf):
        if off != 0:
            return
        b = bytes(buf[:4096])
        n = struct.unpack_from(">H", b, 24)[0]
        if not 1 <= n <= 16:
            self.broken = 0; return
        e = 26 + 12 * n
        for i in range(n):
            _id, o, ln = struct.unpack_from(">III", b, 26 + 12 * i)
            e = max(e, o + ln)
        if e > (1 << 28):
            self.broken = 0
        else:
            self.end = e


class RafWalker(Walker):
    def feed(self, off, buf):
        if off != 0:
            return
        b = bytes(buf[:256])
        v = struct.unpack_from(">6I", b, 84)
        e = max(v[0] + v[1], v[2] + v[3], v[4] + v[5])
        if (1 << 20) <= e <= (1 << 30):
            self.soft_end = e          # a few cameras append data; go on open ended after this
        else:
            self.open_ended = True


class DsStoreWalker(Walker):
    def feed(self, off, buf):
        if off != 0:
            return
        o, sz = struct.unpack_from(">II", bytes(buf[:32]), 8)
        e = 4 + o + sz
        if 4096 <= e <= (64 << 20):
            self.end = e
        else:
            self.open_ended = True


class TextWalker(Walker):
    limit = 1 << 20

    def feed(self, off, buf):
        i = bytes(buf).find(b"\0")
        if i >= 0:
            if off + i == 0:
                self.broken = 0
            else:
                self.end = off + i


class TiffWalker(Walker):
    """TIFF based raw files (ARW, NEF, DNG, CR2...): the image data referenced by the IFDs gives a minimum length."""

    def feed(self, off, buf):
        if off != 0:
            return
        b = bytes(buf)
        bo = "<" if b[:2] == b"II" else ">"
        best = 0; seen = set(); todo = [struct.unpack_from(bo + "I", b, 4)[0]]; n_ifd = 0; make = b""; is_dng = False
        while todo and n_ifd < 64:
            o = todo.pop()
            if o in seen or o < 8 or o + 2 > len(b):
                continue
            seen.add(o); n_ifd += 1
            cnt = struct.unpack_from(bo + "H", b, o)[0]
            if cnt > 512 or o + 2 + 12 * cnt + 4 > len(b):
                continue
            offs = {}; lens = {}
            for i in range(cnt):
                tag, typ, n, val = struct.unpack_from(bo + "HHII", b, o + 2 + 12 * i)
                if typ == 3 and n == 1:
                    val = struct.unpack_from(bo + "H", b, o + 2 + 12 * i + 8)[0]

                def values():
                    if n == 1:
                        return [val]
                    sz = {3: 2, 4: 4, 13: 4}.get(typ)
                    if not sz or n > 100000 or val + sz * n > len(b):
                        return []
                    return list(struct.unpack_from(bo + str(n) + ("H" if sz == 2 else "I"), b, val))
                if tag in (0x0111, 0x0144, 0x0201):
                    offs[tag] = values()
                elif tag in (0x0117, 0x0145, 0x0202):
                    lens[tag] = values()
                elif tag in (0x014A, 0x8769) and typ in (4, 13):
                    todo.extend(values())
                elif tag == 0x010F and typ == 2 and val + n <= len(b):
                    make = b[val: val + n].split(b"\0")[0]
                elif tag == 0xC612:
                    is_dng = True
            for a_, l_ in ((0x0111, 0x0117), (0x0144, 0x0145), (0x0201, 0x0202)):
                for x, y in zip(offs.get(a_, []), lens.get(l_, [])):
                    if x and y and x + y < (1 << 32):
                        best = max(best, x + y)
            nxt = struct.unpack_from(bo + "I", b, o + 2 + 12 * cnt)[0]
            if nxt:
                todo.append(nxt)
        mk = make.upper()
        self.hint = {b"SONY": "arw", b"NIKON": "nef", b"NIKON CORPORATION": "nef", b"CANON": "cr2", b"LEICA CAMERA AG": "dng",
                     b"RICOH IMAGING COMPANY, LTD.": "dng", b"PENTAX": "dng", b"DJI": "dng", b"APPLE": "dng"}.get(mk, "")
        if b[8:10] == b"CR":
            self.hint = "cr2"
        if is_dng:
            self.hint = "dng"
        if best > 4096:
            self.soft_end = best + (best & 1)
        else:
            self.open_ended = True


class JpegWalker(Walker):
    """Marker segments, then the entropy coded scan up to EOI; further images directly behind it (MPF previews) are included."""
    limit = 1 << 20
    _MARK = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")

    def __init__(self, cs):
        super().__init__(cs); self.pos = 0; self.phase = 0; self.images = 0; self.eoi_end = None; self._tail = b""
        self.mpf_end = None; self.mpf_bad = False

    def _mpf(self, seg, seg_off):
        """seg = payload of an APP2 'MPF' segment (after the length), seg_off = its file offset"""
        try:
            base = 4; bo = "<" if seg[4:6] == b"II" else ">"
            ifd = base + struct.unpack_from(bo + "I", seg, base + 4)[0]
            cnt = struct.unpack_from(bo + "H", seg, ifd)[0]
            for i in range(min(cnt, 16)):
                tag, typ, n, val = struct.unpack_from(bo + "HHII", seg, ifd + 2 + 12 * i)
                if tag == 0xB002 and n % 16 == 0:
                    best = 0
                    for k in range(n // 16):
                        _a, size, doff = struct.unpack_from(bo + "III", seg, base + val + 16 * k)
                        best = max(best, (seg_off + base + doff if doff else 0) + size)
                    if best > 0:
                        self.mpf_end = best
        except (struct.error, IndexError):
            pass

    def _stop(self):
        if self.images:
            self.end = self.eoi_end
        else:
            self.broken = self.pos

    def feed(self, off, buf):
        b = bytes(buf)
        if self._tail:
            b = self._tail + b; off -= len(self._tail); self._tail = b""
        end = off + len(b)
        while self.active():
            if self.pos >= end:
                return
            r = self.pos - off
            if self.phase == 0:                                   # SOI
                if end - self.pos < 2:
                    break
                if b[r: r + 2] != b"\xff\xd8":
                    self._stop(); return
                self.pos += 2; self.phase = 1
            elif self.phase == 1:                                 # marker segments
                if end - self.pos < 4:
                    break
                if b[r] != 0xFF:
                    self._stop(); return
                m = b[r + 1]
                if m == 0xFF:
                    self.pos += 1
                elif m == 0xD9:
                    self.images += 1; self.pos += 2; self.eoi_end = self.pos; self.phase = 3
                elif m == 0x01 or 0xD0 <= m <= 0xD8:
                    self.pos += 2
                else:
                    ln = (b[r + 2] << 8) | b[r + 3]
                    if ln < 2:
                        self._stop(); return
                    if m == 0xE2 and self.images == 0 and self.mpf_end is None:
                        if end - self.pos < 2 + ln:
                            break                                  # wait until the whole segment is here
                        if b[r + 4: r + 8] == b"MPF\x00":
                            self._mpf(b[r + 4: r + 2 + ln], self.pos + 4)
                    self.pos += 2 + ln
                    if m == 0xDA:
                        self.phase = 2
            elif self.phase == 2:                                 # entropy coded data
                mm = self._MARK.search(b, r)
                if not mm:
                    self.pos = end - 1 if b[-1] == 0xFF else end
                    break
                self.pos = off + mm.start(); self.phase = 1
            else:                                                 # after EOI: another image right behind it?
                if self.mpf_end is not None and self.images == 1:
                    if self.mpf_end > self.eoi_end:
                        self.end = self.mpf_end; self.notes.append("length from MPF index"); return
                    if self.mpf_end < self.eoi_end:
                        self.mpf_bad = True; self.notes.append("MPF index does not fit the image data")
                    self.mpf_end = None
                cend = -(-self.pos // self.cs) * self.cs          # end of the cluster the EOI is in
                if cend > end:
                    break
                rest = b[r: cend - off]
                q = rest.find(b"\xff\xd8\xff")
                if q >= 0 and not rest[:q].strip(b"\x00\xff"):
                    self.pos += q; self.phase = 0
                else:
                    self.end = self.eoi_end; return
        if self.active() and self.pos < end:
            self._tail = b[self.pos - off:]
            if len(self._tail) > (4 << 20):                       # never happens with sane data
                self.broken = self.pos; self._tail = b""


WALKERS = {"isobmff": BoxWalker, "qt": BoxWalker, "r3d": R3DWalker, "riff": RiffWalker, "png": PngWalker, "jpeg": JpegWalker,
           "appledouble": AppleDoubleWalker, "dsstore": DsStoreWalker, "raf": RafWalker, "xml": TextWalker, "text": TextWalker, "tiff": TiffWalker}


def _guard(cls):
    """Wild data must never stop a long run: an exception inside a parser turns the file into a 'damaged from here' one."""
    raw = cls.__dict__.get("feed")
    if raw is None or getattr(raw, "_guarded", False):
        return

    def feed(self, off, buf):
        try:
            return raw(self, off, buf)
        except Exception as e:
            if self.end is None and self.broken is None:
                self.broken = off
            self.notes.append(f"parser error ({type(e).__name__}): treated as damaged from offset {off}")
            self._carry = b""
    feed._guarded = True
    cls.feed = feed


for _c in set(WALKERS.values()):
    _guard(_c)


# ------------------------------------------------------------------------------------------------ sinks
class NullSink:
    """counts (and optionally hashes) only"""

    def __init__(self, do_hash=False):
        self.n = 0; self.h = hashlib.sha256() if do_hash else None; self.overflow = False

    def write(self, b):
        self.n += len(b)
        if self.h:
            self.h.update(b)

    def digest(self):
        return self.h.hexdigest() if self.h else "-"


class MemSink(NullSink):
    """keeps the data in memory up to `limit` bytes; beyond that only counts (overflow=True)"""

    def __init__(self, limit):
        super().__init__(True); self.limit = limit; self.parts = []

    def write(self, b):
        self.n += len(b)
        if not self.overflow:
            if self.n > self.limit:
                self.overflow = True; self.parts = []; self.h = None
            else:
                self.parts.append(bytes(b)); self.h.update(b)

    def data(self):
        return b"".join(self.parts)


# ------------------------------------------------------------------------------------------------ carver
class Mask:
    """one bit per cluster: clusters that already went into a file (named or FAT-chain) and must be stepped over"""

    def __init__(self, nbits):
        self.b = bytearray((nbits + 7) // 8 + 16); self.n = nbits; self.count = 0

    def get(self, c):
        return self.b[c >> 3] >> (c & 7) & 1

    def set_run(self, s, n):
        b = self.b; a = s; e = s + n
        while a < e and (a & 7):
            if not b[a >> 3] >> (a & 7) & 1:
                self.count += 1
            b[a >> 3] |= 1 << (a & 7); a += 1
        nb = (e - a) >> 3
        if nb > 0:
            i = a >> 3
            self.count += 8 * nb - sum(bin(x).count("1") for x in b[i: i + nb] if x)
            b[i: i + nb] = b"\xff" * nb; a += nb * 8
        while a < e:
            if not b[a >> 3] >> (a & 7) & 1:
                self.count += 1
            b[a >> 3] |= 1 << (a & 7); a += 1

    def next_set(self, c, limit):
        """first cluster >= c that is set, or limit"""
        b = self.b
        while c < limit:
            if not (c & 7):
                i = c >> 3; j = limit >> 3
                if j > i:
                    k = i
                    while k < j:
                        blk = b[k: min(j, k + 4096)]
                        st = blk.lstrip(b"\0")
                        if st:
                            k += len(blk) - len(st); break
                        k += len(blk)
                    c = k << 3
                    if c >= limit:
                        return limit
            if b[c >> 3] >> (c & 7) & 1:
                return c
            c += 1
        return limit

    def next_clear(self, c, limit):
        """first cluster >= c that is not set, or limit"""
        b = self.b
        while c < limit:
            if not (c & 7):
                i = c >> 3; j = limit >> 3
                if j > i:
                    k = i
                    while k < j:
                        blk = b[k: min(j, k + 4096)]
                        st = blk.lstrip(b"\xff")
                        if st:
                            k += len(blk) - len(st); break
                        k += len(blk)
                    c = k << 3
                    if c >= limit:
                        return limit
            if not (b[c >> 3] >> (c & 7) & 1):
                return c
            c += 1
        return limit


class Cur:
    __slots__ = ("kind", "typ", "ext", "info", "first", "walker", "sink", "fed", "pending", "clusters", "embedded",
                 "skipped", "endpos")


class Carver:
    """
    source.read(c, n) -> bytes of n clusters
    make_sink(kind, first_cluster, typ) -> object with write(b)   (kind: 'carved' | 'tail' | 'unk')
    done(info: dict, sink)       called once per file that was cut out
    on_dir(cluster, data)        called for clusters that look like exFAT directory clusters
    should_stop()                polled between reads; span() then returns early
    mask                         Mask of clusters that belong to files recovered otherwise: they are stepped over.
                                 A file that is being followed by its structure goes on behind them (they were
                                 squeezed in between its parts); anything else ends in front of them.
    cutpoints                    clusters where the cut-off end of a still existing file begins ('tail')
    is_eoc(c)                    True if the old FAT says a file ended in cluster c
    glue                         Mask of clusters that the old FAT links as the rest of ONE file whose start is not
                                 known: inside it an empty cluster or an index box does not end the current piece
    cont_heads                   first clusters of such rests that were saved on their own (they lie in several pieces):
                                 a piece that runs straight into one ends there and says so - the two belong together
    """

    def __init__(self, source, cs, make_sink, done, on_dir=None, chunk_clusters=32, should_stop=None,
                 mask=None, cutpoints=(), is_eoc=None, glue=None, cont_heads=None):
        self.src = source; self.cs = cs; self.make_sink = make_sink; self.done = done; self.on_dir = on_dir
        self.K = chunk_clusters; self.zero = bytes(cs); self.z64 = bytes(64)
        self.stats = dict(read_clusters=0, zero_clusters=0, files=0, dir_clusters=0, stepped_over=0)
        self.should_stop = should_stop or (lambda: False)
        self.mask = mask; self.cutpoints = cutpoints; self.is_eoc = is_eoc; self.glue = glue
        self.cont_heads = cont_heads if cont_heads is not None else ()
        self._nosig = -1
        self.open_first = None; self.at = 0      # for the caller's error handling: first cluster of the open piece, position

    def _is_zero(self, d):
        return d[:64] == self.z64 and d == self.zero

    def _open(self, kind, typ, ext, info, first):
        cur = Cur(); cur.kind = kind; cur.typ = typ; cur.ext = ext; cur.info = info; cur.first = first
        cur.walker = WALKERS[typ](self.cs) if typ in WALKERS else None
        cur.sink = self.make_sink(kind, first, typ)
        cur.fed = 0; cur.pending = None; cur.clusters = 0; cur.embedded = []; cur.skipped = 0; cur.endpos = first
        self.open_first = first
        return cur

    def _close(self, cur, exact, complete, why):
        trimmed = 0
        if cur.pending is not None:
            p = cur.pending
            if not exact:
                q = p.rstrip(b"\0") or p[:1]
                if cur.typ == "zip":
                    k = p.rfind(b"PK\x05\x06")
                    if k >= 0 and k + 22 <= len(p):
                        e = k + 22 + (p[k + 20] | (p[k + 21] << 8))
                        if e <= len(p) and not p[e:].strip(b"\0"):
                            q = p[:e]
                trimmed = len(p) - len(q); p = q
            cur.sink.write(p); cur.pending = None
        w = cur.walker
        notes = list(w.notes) if w else []
        if trimmed:
            notes.append(f"trailing zeros trimmed {trimmed}")
        if isinstance(w, BoxWalker):
            notes.append("boxes " + w.summary())
            if w.boxes:
                miss = w.index_note()
                if miss:
                    complete = False; notes.append(miss)
        if cur.embedded:
            notes.append("file signatures seen inside: " + " ".join(cur.embedded[:6]))
        if cur.skipped:
            notes.append(f"stepped over {cur.skipped} clusters of other files")
        if cur.clusters == 0:
            self._nosig = cur.first                       # never try to start a file at this cluster again
        if w is not None and w.broken is not None:
            complete = False
        self.stats["files"] += 1
        self.done(dict(kind=cur.kind, typ=cur.typ, ext=cur.ext, info=cur.info, first=cur.first, clusters=cur.clusters,
                       bytes=cur.sink.n, exact=exact, complete=complete, hint=(w.hint if w else ""), notes=notes, why=why,
                       endpos=max(cur.endpos, cur.first + (1 if cur.clusters else 0))),
                  cur.sink)
        self.open_first = None

    def _structured(self, cur):
        w = cur.walker
        if w is None or w.broken is not None or w.open_ended:
            return False
        if w.end is not None:
            return True
        if w.soft_end is not None:
            return cur.fed < w.soft_end
        return True

    def _hold(self, cur, mv, o, keep, pos):
        """append `keep` bytes (whole clusters) from mv[o:], holding the last cluster back for zero trimming"""
        cs = self.cs
        if keep <= 0:
            return
        if cur.pending is not None:
            cur.sink.write(cur.pending); cur.pending = None
        if keep > cs:
            cur.sink.write(mv[o: o + keep - cs])
        cur.pending = bytes(mv[o + keep - cs: o + keep])
        cur.fed += keep; cur.clusters += keep // cs; cur.endpos = pos + keep // cs

    def span(self, a, b, leading_kind="unk"):
        """Carve clusters [a, b). Returns b, or (when stopped early) the cluster from which the work must be redone."""
        cs = self.cs; cur = None; c = a; mask = self.mask
        self.open_first = None
        while c < b:
            self.at = c
            if self.should_stop():
                if cur is not None:
                    ab = getattr(cur.sink, "abort", None)
                    if ab:
                        ab()
                    return cur.first
                return c
            if mask is not None:
                c2 = mask.next_clear(c, b)
                if c2 != c:
                    self.stats["stepped_over"] += c2 - c
                    if cur is not None:
                        if c in self.cont_heads and cur.endpos == c:
                            self._close(cur, False, cur.walker is None,
                                        f"continues in the FAT chain that starts at cluster {c}"); cur = None
                        elif self._structured(cur):
                            cur.skipped += c2 - c         # its structure will tell whether it really goes on behind them
                        else:
                            self._close(cur, False, True, "clusters of another file follow"); cur = None
                    c = c2
                    continue
                n = min(self.K, b - c, mask.next_set(c, min(b, c + self.K)) - c)
            else:
                n = min(self.K, b - c)
            buf = self.src.read(c, n)
            self.stats["read_clusters"] += n
            mv = memoryview(buf)
            i = 0
            while i < n:
                o = i * cs
                if cur is not None and self._structured(cur):
                    w = cur.walker
                    take = (n - i) * cs
                    if w.limit:
                        take = min(take, -(-w.limit // cs) * cs)
                    if w.end is None and w.soft_end is not None:
                        take = min(take, -(-(w.soft_end - cur.fed) // cs) * cs)
                    if w.end is None:
                        kf = None
                        for k in range(take // cs):
                            if cur.fed + k * cs == 0:
                                continue
                            q = o + k * cs
                            sgk = signature(mv[q: q + 512])
                            if sgk is None or sgk[0] == "exfatdir" or (sgk[0] == "qt" and isinstance(w, BoxWalker)):
                                continue
                            kf = k; break
                        if kf is None:
                            w.feed(cur.fed, mv[o: o + take])
                        else:
                            # another file starts on this cluster boundary: whatever the structure says, this one ends here
                            take = kf * cs
                            if take:
                                w.feed(cur.fed, mv[o: o + take])
                            if w.end is None or w.end > cur.fed + take:
                                w.end = None
                                if isinstance(w, BoxWalker) and w.broken is None and not w.open_ended and w.next == cur.fed + take:
                                    w.end = cur.fed + take
                                elif isinstance(w, R3DWalker) and w.broken is None and w.chunks >= 2 and w.next == cur.fed + take:
                                    w.end = cur.fed + take
                                    w.notes.append("no REOF end marker (the camera did not close this file)")
                                elif w.broken is None or w.broken > cur.fed + take:
                                    w.broken = cur.fed + take
                                    w.notes.append("another file starts inside this one")
                                    cur.embedded.append(str(c + i + kf))
                        if w.broken is not None and isinstance(w, R3DWalker) and w.chunks >= 2 and w.broken == w.next \
                                and cur.fed < w.broken <= cur.fed + take:
                            e = w.broken - cur.fed                    # all chunks fit, only the end marker is missing
                            if not bytes(mv[o + e: o + -(-e // cs) * cs]).strip(b"\0"):
                                w.end = w.broken; w.broken = None
                                w.notes[-1:] = ["no REOF end marker (the camera did not close this file)"]
                    if w.end is not None:
                        left = w.end - cur.fed
                        if left <= take:
                            used = 0
                            if left > 0:
                                cur.sink.write(mv[o: o + left]); used = -(-left // cs)
                                cur.endpos = c + i + used
                            cur.fed = w.end; cur.clusters += used
                            self._close(cur, True, True, "structure end"); cur = None
                            i += used
                            continue
                        cur.sink.write(mv[o: o + take]); cur.fed += take; cur.clusters += take // cs; i += take // cs
                        cur.endpos = c + i
                        continue
                    if w.broken is not None:
                        keep = min(take, -(-(w.broken - cur.fed) // cs) * cs) if w.broken > cur.fed else 0
                        self._hold(cur, mv, o, keep, c + i); i += keep // cs
                        continue
                    if w.open_ended:
                        continue                                  # handled cluster by cluster below
                    if w.soft_end is not None and cur.fed + take >= w.soft_end:
                        keep = min(take, -(-(w.soft_end - cur.fed) // cs) * cs)
                        slack = mv[o + (w.soft_end - cur.fed): o + keep]
                        if not bytes(slack).strip(b"\0"):          # nothing but zeros behind the last referenced byte
                            w.end = w.soft_end
                            continue
                        self._hold(cur, mv, o, keep, c + i); i += keep // cs
                        self._close(cur, False, True, "end of image data (a short trailer may follow)"); cur = None
                        continue
                    cur.sink.write(mv[o: o + take]); cur.fed += take; cur.clusters += take // cs; i += take // cs
                    cur.endpos = c + i
                    continue
                # ---- nothing open, or an open-ended file: decide cluster by cluster
                d = mv[o: o + cs]
                own_first = cur is not None and cur.fed == 0
                sg = None if (own_first or (c + i) == self._nosig) else signature(d)
                glued = self.glue is not None and self.glue.get(c + i)
                if glued and sg is not None and sg[0] == "qt":
                    sg = None                                     # the index box of the file this cluster belongs to
                if sg is not None and sg[0] == "exfatdir":
                    if cur is not None:
                        self._close(cur, False, True, "directory cluster follows"); cur = None
                    self.stats["dir_clusters"] += 1
                    if self.on_dir:
                        self.on_dir(c + i, bytes(d))
                    i += 1
                    continue
                if sg is not None:
                    if cur is not None:
                        self._close(cur, False, True, "next file starts"); cur = None
                    cur = self._open("carved", sg[0], sg[1], sg[2], c + i)
                    continue
                z = (not own_first) and (not glued) and self._is_zero(d)
                if cur is None:
                    if z:
                        self.stats["zero_clusters"] += 1; i += 1
                        continue
                    if (c + i) != self._nosig and not glued and looks_like_text(d):
                        cur = self._open("carved", "text", "txt", "", c + i)
                        continue
                    kind = "tail" if ((c + i) in self.cutpoints or (c + i == a and leading_kind == "tail")) else "unk"
                    cur = self._open(kind, "data", "bin", "", c + i)
                elif z:
                    self._close(cur, False, True, "zero cluster follows"); cur = None
                    self.stats["zero_clusters"] += 1; i += 1
                    continue
                self._hold(cur, mv, o, cs, c + i)
                i += 1
                if self.is_eoc is not None and self.is_eoc(c + i - 1) and not self._structured(cur):
                    self._close(cur, False, True, "end of FAT chain"); cur = None
            c += n
        if cur is not None:
            w = cur.walker
            if isinstance(w, BoxWalker) and w.active() and w.next == cur.fed and cur.fed > 0:
                self._close(cur, True, True, "structure end at end of span")
            elif self._structured(cur):
                self._close(cur, False, False, "end of span inside structure")
            else:
                self._close(cur, False, True, "end of span")
        return b
