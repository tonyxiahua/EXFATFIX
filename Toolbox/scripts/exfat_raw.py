#!/usr/bin/python3
"""
exfat_raw.py - READ-ONLY exFAT parser that talks to the raw device / image directly
(64-bit offsets everywhere), bypassing the OS file-system driver.

The device is only ever opened with O_RDONLY. Nothing in here can write to it.

  info                       boot sector, FAT, bitmap, root directory summary
  ls <cluster|/path>         list one directory (raw view)
  hexdump <cluster> [n]      hex dump the first n bytes of a cluster
  probe <cluster> ...        classify cluster contents (zero / directory / data)
  walk <out.tsv>             walk the whole tree, write a manifest
  extract </path|cluster> <dest>   copy a file or directory tree out via raw reads
"""
import os, sys, struct, time, hashlib, errno, json, stat, ctypes

ALIGN = 4096
ATTR_DIR = 0x10
EOC = 0xFFFFFFFF
BAD = 0xFFFFFFF7


def u16(b, o): return struct.unpack_from("<H", b, o)[0]
def u32(b, o): return struct.unpack_from("<I", b, o)[0]
def u64(b, o): return struct.unpack_from("<Q", b, o)[0]


def dos_time(ts, cs=0, tz=0):
    """exFAT timestamp -> (epoch seconds as float, text)."""
    sec = (ts & 0x1F) * 2; mi = (ts >> 5) & 0x3F; hr = (ts >> 11) & 0x1F
    day = (ts >> 16) & 0x1F; mon = (ts >> 21) & 0x0F; yr = ((ts >> 25) & 0x7F) + 1980
    txt = f"{yr:04d}-{mon:02d}-{day:02d} {hr:02d}:{mi:02d}:{sec:02d}"
    try:
        import calendar
        if not (1 <= mon <= 12 and 1 <= day <= 31):
            return 0.0, txt
        base = calendar.timegm((yr, mon, day, hr, mi, sec, 0, 0, 0))
        base += cs / 100.0
        if tz & 0x80:                         # offset valid: 15 minute units, 7-bit signed
            off = tz & 0x7F
            if off >= 0x40: off -= 0x80
            base -= off * 15 * 60
        else:                                 # local time of the writer: interpret as local time here
            base = time.mktime((yr, mon, day, hr, mi, sec, 0, 0, -1)) + cs / 100.0
        return base, txt
    except Exception:
        return 0.0, txt


def set_checksum(data):
    cs = 0
    for i, b in enumerate(data):
        if i == 2 or i == 3:
            continue
        cs = (((cs << 15) | (cs >> 1)) & 0xFFFF)
        cs = (cs + b) & 0xFFFF
    return cs


class Entry:
    __slots__ = ("name", "attr", "first", "size", "valid", "nofat", "ctime", "mtime", "atime", "mtxt", "ctxt",
                 "cksum_ok", "dir_cluster", "dir_off", "deleted", "nsec", "name_hash")

    @property
    def is_dir(self):
        return bool(self.attr & ATTR_DIR)


class DeviceGone(Exception):
    """The device does not answer any more (pulled out, switched off)."""


class ExFAT:
    def __init__(self, path):
        self.path = path
        self.fd = os.open(path, os.O_RDONLY)          # read-only, always
        bs = self.first_sector = self.pread(0, 512)
        if bs[3:11] != b"EXFAT   ":
            raise SystemExit(f"{path}: not an exFAT boot sector (found {bs[3:11]!r})")
        self.boot = bs
        self.part_off = u64(bs, 64); self.vol_len = u64(bs, 72)
        self.fat_off = u32(bs, 80); self.fat_len = u32(bs, 84)
        self.heap_off = u32(bs, 88); self.cluster_count = u32(bs, 92)
        self.root_cluster = u32(bs, 96); self.serial = u32(bs, 100)
        self.fsrev = u16(bs, 104); self.flags = u16(bs, 106)
        self.bps_shift = bs[108]; self.spc_shift = bs[109]; self.nfats = bs[110]
        self.pct = bs[112]
        self.bps = 1 << self.bps_shift
        self.csize = self.bps << self.spc_shift
        self.heap_byte = self.heap_off << self.bps_shift
        self.fat_byte = self.fat_off << self.bps_shift
        self._fat_cache = {}
        self.bitmap = None

    # ----- low level -----
    def pread(self, off, n):
        a = off - (off % ALIGN)
        end = off + n
        e = end + (-end % ALIGN)
        out = bytearray()
        pos = a
        while pos < e:
            b = os.pread(self.fd, min(e - pos, 16 << 20), pos)
            if not b:
                break
            out += b; pos += len(b)
        return bytes(out[off - a: off - a + n])

    def alive(self):
        """Does the device still answer, and is it still the disk that was opened?"""
        try:
            return self.pread(0, 512) == self.first_sector
        except OSError:
            return False

    def read_or_zeros(self, off, n):
        """(n bytes, how many of them are unreadable and therefore zeros).  Only for spots that stay unreadable while the
        device answers: if it is gone, DeviceGone is raised - nothing is ever "recovered" as zeros then."""
        try:
            b = self.pread(off, n)
            if len(b) == n:
                return b, 0
        except OSError:
            pass
        time.sleep(1)                      # a disk that was just pulled out may answer for a moment longer
        if not self.alive():
            raise DeviceGone(f"the disk stopped answering (at byte {off})")
        out = []; bad = 0
        for a in range(off, off + n, 256 << 10):
            m = min(256 << 10, off + n - a)
            try:
                b = self.pread(a, m)
                if len(b) == m:
                    out.append(b); continue
            except OSError:
                pass
            for o in range(a, a + m, 4096):
                k = min(4096, a + m - o)
                try:
                    b = self.pread(o, k)
                except OSError:
                    b = b""
                bad += k - len(b); out.append(b + bytes(k - len(b)))
            if not self.alive():
                raise DeviceGone(f"the disk stopped answering (at byte {a})")
        return b"".join(out), bad

    def valid_cluster(self, c):
        return 2 <= c < self.cluster_count + 2

    def coff(self, c):
        return self.heap_byte + (c - 2) * self.csize

    def read_cluster(self, c, n=None):
        return self.pread(self.coff(c), self.csize if n is None else n)

    def fat(self, c):
        blk = (c * 4) >> 20
        d = self._fat_cache.get(blk)
        if d is None:
            if len(self._fat_cache) > 256:
                self._fat_cache.clear()
            d = self.pread(self.fat_byte + (blk << 20), 1 << 20)
            self._fat_cache[blk] = d
        return u32(d, (c * 4) & 0xFFFFF)

    def chain(self, first, size=None, nofat=False, limit=None):
        """Return (list of (start_cluster, count) runs, problem or None)."""
        if not self.valid_cluster(first):
            return [], f"first cluster {first} out of range"
        if nofat:
            n = max(1, -(-size // self.csize)) if size is not None else 1
            if first + n > self.cluster_count + 2:
                return [(first, self.cluster_count + 2 - first)], "contiguous run passes end of volume"
            return [(first, n)], None
        need = -(-size // self.csize) if size else None
        runs = []; c = first; seen = 0; maxn = limit or (need if need else self.cluster_count)
        start = c; cnt = 1
        while True:
            seen += 1
            if need is not None and seen >= need:
                runs.append((start, cnt)); return runs, None
            nx = self.fat(c)
            if nx == EOC or nx >= 0xFFFFFFF8:
                runs.append((start, cnt))
                return runs, (None if need is None else f"chain ends after {seen} clusters, need {need}")
            if not self.valid_cluster(nx):
                runs.append((start, cnt)); return runs, f"bad FAT link {c}->{nx:#x} after {seen} clusters"
            if seen > maxn:
                runs.append((start, cnt)); return runs, "chain longer than expected (loop?)"
            if nx == c + 1:
                cnt += 1
            else:
                runs.append((start, cnt)); start = nx; cnt = 1
            c = nx

    def read_runs(self, runs, maxbytes=None):
        out = bytearray()
        for s, n in runs:
            want = n * self.csize
            if maxbytes is not None:
                want = min(want, maxbytes - len(out))
            if want <= 0:
                break
            out += self.pread(self.coff(s), want)
        return bytes(out)

    # ----- directories -----
    def parse_dir(self, data, dir_cluster=0, include_deleted=False, stats=None):
        ents = []; i = 0; n = len(data) // 32
        st = stats if stats is not None else {}
        st.setdefault("bad_sets", 0); st.setdefault("unknown_types", {}); st.setdefault("end_at", None)
        while i < n:
            o = i * 32; t = data[o]
            if t == 0x00:
                st["end_at"] = i; break
            if t == 0x85 or (include_deleted and t == 0x05):
                sc = data[o + 1]
                if sc < 2 or i + sc >= n + 0 and (i + sc) * 32 + 32 > len(data):
                    st["bad_sets"] += 1; i += 1; continue
                setb = data[o: o + 32 * (sc + 1)]
                s = setb[32:64]
                want_stream = 0xC0 if t == 0x85 else 0x40
                want_name = 0xC1 if t == 0x85 else 0x41
                if s[0] != want_stream:
                    st["bad_sets"] += 1; i += 1; continue
                e = Entry()
                e.deleted = (t == 0x05)
                e.nsec = sc
                e.attr = u16(setb, 4)
                e.ctime, e.ctxt = dos_time(u32(setb, 8), setb[20], setb[22])
                e.mtime, e.mtxt = dos_time(u32(setb, 12), setb[21], setb[23])
                e.atime, _ = dos_time(u32(setb, 16), 0, setb[24])
                flags = s[1]; namelen = s[3]
                e.nofat = bool(flags & 2)
                e.name_hash = u16(s, 4)
                e.valid = u64(s, 8); e.first = u32(s, 20); e.size = u64(s, 24)
                name = b""
                ok = True
                for k in range(2, sc + 1):
                    ne = setb[32 * k: 32 * k + 32]
                    if ne[0] != want_name:
                        if ne[0] in (0xC1, 0x41):
                            pass
                        else:
                            continue        # vendor / other secondary entries
                    name += ne[2:32]
                try:
                    e.name = name[: namelen * 2].decode("utf-16-le", errors="replace")
                except Exception:
                    e.name = "?"; ok = False
                e.cksum_ok = (set_checksum(setb) == u16(setb, 2)) if not e.deleted else None
                e.dir_cluster = dir_cluster; e.dir_off = o
                if e.cksum_ok is False:
                    st["bad_sets"] += 1
                ents.append(e)
                i += sc + 1
                continue
            if t in (0x81, 0x82, 0x83, 0xA0, 0xA1, 0xA2, 0xE0, 0xE1) or t < 0x80:
                i += 1; continue
            if t in (0xC0, 0xC1):
                st["unknown_types"]["orphan_secondary"] = st["unknown_types"].get("orphan_secondary", 0) + 1
                i += 1; continue
            st["unknown_types"][f"{t:#04x}"] = st["unknown_types"].get(f"{t:#04x}", 0) + 1
            i += 1
        return ents

    def dir_data(self, first, size=None, nofat=False):
        if nofat and size:
            runs, prob = self.chain(first, size, True)
        else:
            runs, prob = self.chain(first, None, False, limit=1 << 20)
        total = sum(n for _, n in runs)
        if total > 65536:          # 16 GiB of directory at 256K clusters: nonsense
            return b"", runs, "directory chain absurdly long"
        return self.read_runs(runs), runs, prob

    def listdir(self, first, size=None, nofat=False, include_deleted=False):
        data, runs, prob = self.dir_data(first, size, nofat)
        st = {}
        ents = self.parse_dir(data, first, include_deleted, st)
        return ents, st, prob, runs

    def classify(self, c, nbytes=None):
        """What does this cluster look like?"""
        d = self.read_cluster(c, nbytes)
        if not any(d):
            return "ZERO", {}
        st = {}
        ents = self.parse_dir(d, c, False, st)
        n = len(d) // 32
        end = st["end_at"] if st["end_at"] is not None else n
        types = {}
        for i in range(min(end, n)):
            types[d[i * 32]] = types.get(d[i * 32], 0) + 1
        known = sum(v for k, v in types.items() if k in (0x85, 0xC0, 0xC1, 0x05, 0x40, 0x41, 0x81, 0x82, 0x83))
        tot = sum(types.values()) or 1
        good = [e for e in ents if e.cksum_ok]
        tail_zero = st["end_at"] is not None and not any(d[st["end_at"] * 32:])
        if good and known / tot > 0.9:
            kind = "DIRECTORY"
        elif known / tot > 0.9 and end > 0:
            kind = "DIRECTORY?(entries but checksum bad)"
        else:
            kind = "DATA"
        return kind, dict(entries=len(ents), good=len(good), end_at=st["end_at"], tail_zero=tail_zero,
                          known_ratio=round(known / tot, 3), names=[e.name for e in good[:6]])

    def load_bitmap(self):
        if self.bitmap is not None:
            return
        root, _, _ = self.dir_data(self.root_cluster)
        for i in range(0, len(root), 32):
            if root[i] == 0x81 and not (root[i + 1] & 1):
                fc = u32(root, i + 20); ln = u64(root, i + 24)
                self.bitmap_first = fc; self.bitmap_len = ln
                runs, prob = self.chain(fc, ln, False)
                self.bitmap = self.read_runs(runs, ln)
                self.bitmap_prob = prob
                return
            if root[i] == 0:
                break
        raise SystemExit("allocation bitmap entry not found in root directory")

    def allocated(self, c):
        self.load_bitmap()
        i = c - 2
        return bool(self.bitmap[i >> 3] & (1 << (i & 7)))

    def resolve(self, path):
        """Return Entry-like tuple for /a/b/c (case-insensitive)."""
        parts = [p for p in path.split("/") if p]
        cur_first, cur_size, cur_nofat = self.root_cluster, None, False
        ent = None
        for p in parts:
            ents, st, prob, _ = self.listdir(cur_first, cur_size, cur_nofat)
            m = [e for e in ents if e.name.casefold() == p.casefold()]
            if not m:
                import unicodedata
                m = [e for e in ents if unicodedata.normalize("NFC", e.name).casefold() == unicodedata.normalize("NFC", p).casefold()]
            if not m:
                raise SystemExit(f"not found: {p!r} in {path!r}")
            ent = m[0]
            cur_first, cur_size, cur_nofat = ent.first, ent.size, ent.nofat
        return ent


def hexdump(b, base=0, width=32):
    lines = []
    for i in range(0, len(b), width):
        row = b[i:i + width]
        hx = " ".join(f"{x:02x}" for x in row)
        asc = "".join(chr(x) if 32 <= x < 127 else "." for x in row)
        lines.append(f"{base + i:08x}  {hx:<{width * 3}} {asc}")
    return "\n".join(lines)


def fmt_ent(e, fs):
    fl = ("D" if e.is_dir else "-") + ("C" if e.nofat else "F") + ("" if e.cksum_ok else "!cksum") + ("x" if e.deleted else "")
    hi = "HI" if e.first >= (1 << 26) else "lo"
    return f"{fl:4} {e.first:>9} {hi} size={e.size:>14} valid={e.valid:>14} {e.mtxt}  {e.name!r}"


def cmd_info(fs, args):
    print(f"device            : {fs.path}")
    print(f"partition offset  : {fs.part_off} sectors")
    print(f"volume length     : {fs.vol_len} sectors = {fs.vol_len * fs.bps / 1e12:.3f} TB")
    print(f"bytes/sector      : {fs.bps}   sectors/cluster: {1 << fs.spc_shift}   cluster size: {fs.csize}")
    print(f"FAT offset/length : {fs.fat_off} / {fs.fat_len} sectors   ({fs.nfats} FAT)")
    print(f"cluster heap off  : {fs.heap_off} sectors (byte {fs.heap_byte})")
    print(f"cluster count     : {fs.cluster_count}  (2^26 = {1 << 26}; clusters beyond 2^26: {max(0, fs.cluster_count + 2 - (1 << 26))})")
    print(f"byte offset of cluster 2^26: {fs.coff(1 << 26)} = {fs.coff(1 << 26) / 2 ** 40:.4f} TiB")
    print(f"root dir cluster  : {fs.root_cluster}")
    print(f"serial            : {fs.serial:08X}   fs revision: {fs.fsrev >> 8}.{fs.fsrev & 255}")
    print(f"volume flags      : {fs.flags:#06x}  ActiveFat={fs.flags & 1} VolumeDirty={(fs.flags >> 1) & 1} MediaFailure={(fs.flags >> 2) & 1}")
    print(f"percent in use    : {fs.pct}")
    bb = fs.pread(12 * fs.bps, 512)
    print(f"backup boot sector: {'identical' if bb == fs.boot else 'DIFFERS'}" + ("" if bb == fs.boot else f" (flags there {u16(bb, 106):#06x}, pct {bb[112]})"))
    need_fat = (fs.cluster_count + 2) * 4
    print(f"FAT bytes needed  : {need_fat}  available: {fs.fat_len * fs.bps}  {'ok' if need_fat <= fs.fat_len * fs.bps else 'TOO SMALL'}")
    print(f"FAT[0],FAT[1]     : {fs.fat(0):#010x} {fs.fat(1):#010x}")
    data, runs, prob = fs.dir_data(fs.root_cluster)
    print(f"root dir chain    : {runs}  problem={prob}  bytes={len(data)}")
    for i in range(0, len(data), 32):
        t = data[i]
        if t == 0:
            break
        if t == 0x81:
            print(f"  bitmap entry    : flags={data[i + 1]} first={u32(data, i + 20)} len={u64(data, i + 24)} (need {-(-fs.cluster_count // 8)})")
        elif t == 0x82:
            print(f"  upcase entry    : first={u32(data, i + 20)} len={u64(data, i + 24)} checksum={u32(data, i + 4):#x}")
        elif t == 0x83:
            print(f"  volume label    : {data[i + 2: i + 2 + data[i + 1] * 2].decode('utf-16-le', 'replace')!r}")
    fs.load_bitmap()
    used = sum(bin(b).count("1") for b in fs.bitmap[: -(-fs.cluster_count // 8)])
    hi_bytes = fs.bitmap[(1 << 26) // 8:]
    used_hi = sum(bin(b).count("1") for b in hi_bytes)
    print(f"bitmap            : chain problem={fs.bitmap_prob} allocated clusters={used} ({used * fs.csize / 1e12:.3f} TB), of which at/after cluster 2^26: {used_hi} ({used_hi * fs.csize / 1e12:.3f} TB)")


def cmd_ls(fs, args):
    t = args[0]
    deleted = "--deleted" in args
    if t.startswith("/"):
        if t.strip("/") == "":
            first, size, nofat = fs.root_cluster, None, False
        else:
            e = fs.resolve(t); first, size, nofat = e.first, e.size, e.nofat
            print("# " + fmt_ent(e, fs))
    else:
        first, size, nofat = int(t), None, False
    ents, st, prob, runs = fs.listdir(first, size, nofat, deleted)
    print(f"# dir first_cluster={first} runs={runs[:8]} problem={prob} parse={st}")
    for e in ents:
        print(fmt_ent(e, fs))
    print(f"# {len(ents)} entries")


def cmd_hexdump(fs, args):
    c = int(args[0]); n = int(args[1]) if len(args) > 1 else 256
    print(f"cluster {c} @ byte {fs.coff(c)} ({fs.coff(c) / 2 ** 40:.4f} TiB) allocated={fs.allocated(c)} FAT={fs.fat(c):#010x}")
    print(hexdump(fs.read_cluster(c, n)))


def cmd_probe(fs, args):
    for a in args:
        c = int(a)
        if not fs.valid_cluster(c):
            print(f"{c}: out of range"); continue
        kind, info = fs.classify(c)
        print(f"{c:>9} alloc={int(fs.allocated(c))} FAT={fs.fat(c):#010x} -> {kind} {json.dumps(info, ensure_ascii=False)}")


def walk(fs, out, on_file=None, start=None, max_depth=64):
    """Depth-first raw walk. Yields nothing; writes TSV rows."""
    stats = dict(dirs=0, files=0, bytes=0, bad_dirs=0, bad_cksum=0, hi_dirs=0, hi_files=0)
    seen = set()
    stack = [("", fs.root_cluster, None, False, 0)] if start is None else [start]
    while stack:
        rel, first, size, nofat, depth = stack.pop()
        if first in seen:
            out.write(f"LOOP\t{first}\t0\t0\t-\t-\t{rel}\n"); continue
        seen.add(first)
        try:
            ents, st, prob, runs = fs.listdir(first, size, nofat)
        except OSError as e:
            out.write(f"DIR_IOERR\t{first}\t0\t0\t-\t{errno.errorcode.get(e.errno, e.errno)}\t{rel}\n"); stats["bad_dirs"] += 1; continue
        stats["dirs"] += 1
        junk = sum(st["unknown_types"].values()) + st["bad_sets"]
        if junk or prob:
            out.write(f"DIR_SUSPECT\t{first}\t{len(ents)}\t{junk}\t-\t{prob or ''} {json.dumps(st['unknown_types'])}\t{rel}\n")
            if not ents:
                stats["bad_dirs"] += 1
        for e in ents:
            r = (rel + "/" + e.name) if rel else e.name
            r = r.replace("\t", "\\t").replace("\n", "\\n")
            if not e.cksum_ok:
                stats["bad_cksum"] += 1
            if e.is_dir:
                if e.first >= 1 << 26: stats["hi_dirs"] += 1
                out.write(f"d\t{e.first}\t{e.size}\t{int(e.mtime)}\t{'C' if e.nofat else 'F'}\t{'ok' if e.cksum_ok else 'CKSUM'}\t{r}\n")
                if depth < max_depth and fs.valid_cluster(e.first):
                    stack.append((r, e.first, e.size, e.nofat, depth + 1))
            else:
                stats["files"] += 1; stats["bytes"] += e.size
                if e.first >= 1 << 26: stats["hi_files"] += 1
                out.write(f"f\t{e.first}\t{e.size}\t{int(e.mtime)}\t{'C' if e.nofat else 'F'}\t{'ok' if e.cksum_ok else 'CKSUM'}\t{r}\n")
    return stats


def cmd_walk(fs, args):
    t0 = time.time()
    start = None
    if len(args) > 1:
        e = fs.resolve(args[1]); start = (args[1].strip("/"), e.first, e.size, e.nofat, 0)
    with open(args[0], "w", encoding="utf-8", errors="surrogateescape") as out:
        out.write("kind\tfirst_cluster\tsize\tmtime\tchain\tstatus\tpath\n")
        st = walk(fs, out, start=start)
    st["elapsed_s"] = round(time.time() - t0)
    print(json.dumps(st))


PARTIAL = ".rescue_raw"                    # not .rescue_partial: those are the half-copied files of rescue_copy.py


def no_place(device, path):
    """Why nothing may be written to the disk that path is (or will be) on; "" if there is no reason."""
    path = os.path.abspath(path)
    while not os.path.isdir(path):
        path = os.path.dirname(path)
    libc = ctypes.CDLL(None, use_errno=True); b = ctypes.create_string_buffer(2168)          # struct statfs
    if getattr(libc, "statfs$INODE64", libc.statfs)(os.fsencode(path), b) != 0:
        return f"cannot look at the disk of {path}: {os.strerror(ctypes.get_errno())}"
    kind, node = (b.raw[o:o + n].split(b"\0")[0].decode("utf-8", "replace") for o, n in ((72, 16), (1112, 1024)))
    if node == device.replace("/dev/r", "/dev/", 1):
        return f"{path} is on the disk that is to be read"
    if kind == "exfat" and u32(b, 0) * u64(b, 8) > 16 << 40:
        return f"{path} is on an exFAT disk of more than 16 TiB: macOS damages such disks when it writes to them"
    return ""


def there(path):
    """lstat; None only if there is nothing: any other error does not prove that."""
    try:
        return os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None


def sha_of(path, n=None):
    """SHA-256 of a file; with n: of its first n bytes, None if anything but zeros comes after them."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            k = len(b) if n is None else min(len(b), n)
            h.update(b[:k]); n = None if n is None else n - k
            if b[k:].strip(b"\0"):
                return None
    return h.hexdigest()


def extract_file(fs, e, dest, log):
    """Copy one file out through raw reads. Returns (status, sha256).  A file with unreadable spots keeps today's date, so
    that the next run reads it again.  Anything else that is at this place already is kept under another name."""
    was = there(dest)
    if e.size == 0:
        status = "OK"; digest = hashlib.sha256().hexdigest()
        if was is not None and was.st_size:
            log(f"{dest} exists and is not empty: left as it is (on the disk this file is empty)")
            return status, digest
        open(dest, "wb").close()
    else:
        runs, prob = fs.chain(e.first, e.size, e.nofat)
        got = sum(n for _, n in runs) * fs.csize
        status = "OK"
        if prob or got < e.size:
            status = "TRUNCATED_CHAIN"
            log(f"chain problem for {dest}: {prob}; have {got} of {e.size} bytes")
        h = hashlib.sha256(); left = min(e.size, got); vleft = min(e.valid, left) if e.valid <= e.size else left
        tmp = dest + PARTIAL
        with open(tmp, "wb") as f:
            for s, n in runs:
                pos = fs.coff(s); rb = n * fs.csize
                while rb > 0 and left > 0:
                    k = min(rb, left, 8 << 20)
                    b, bad = fs.read_or_zeros(pos, k)
                    if bad:
                        status = "DAMAGED"; log(f"{bad} unreadable bytes at byte {pos} len {k} for {dest}")
                    if vleft < k:                 # beyond ValidDataLength the content is defined as zeros
                        b = b[:max(vleft, 0)] + b"\0" * (k - max(vleft, 0))
                    h.update(b); f.write(b)
                    pos += k; rb -= k; left -= k; vleft -= k
        digest = h.hexdigest()
        if was is not None and (not stat.S_ISREG(was.st_mode) or was.st_size != os.path.getsize(tmp) or sha_of(dest) != digest):
            base, ext = os.path.splitext(dest); k = 1
            while there(f"{base}.before{k}{ext}") is not None:
                k += 1
            os.rename(dest, f"{base}.before{k}{ext}"); log(f"{dest} existed: its old content is now {base}.before{k}{ext}")
        os.replace(tmp, dest)
    if status == "DAMAGED":
        return status, digest
    try:
        bt = e.ctime or e.mtime
        if bt: os.utime(dest, (bt, bt))
        if e.mtime: os.utime(dest, (e.mtime, e.mtime))
    except OSError:
        pass
    return status, digest


def cmd_extract(fs, args):
    src, dest = args[0], args[1]
    manifest = open(args[2], "a", encoding="utf-8") if len(args) > 2 else None
    def log(m): print(m, flush=True)
    if src.startswith("/") and src.strip("/") == "":
        e = Entry(); e.first = fs.root_cluster; e.size = 0; e.nofat = False; e.attr = ATTR_DIR; e.name = ""
        e.mtime = e.ctime = 0; e.valid = 0
    elif src.startswith("/"):
        e = fs.resolve(src)
    else:
        e = Entry(); e.first = int(src); e.size = 0; e.nofat = False; e.attr = ATTR_DIR; e.name = f"cluster_{src}"
        e.mtime = e.ctime = 0; e.valid = 0
    tot = dict(files=0, bytes=0, dirs=0, problems=0)
    def rec(e, dpath, rel, depth=0):
        if e.is_dir:
            os.makedirs(dpath, exist_ok=True); tot["dirs"] += 1
            ents, st, prob, _ = fs.listdir(e.first, e.size or None, e.nofat and bool(e.size))
            if prob or st["bad_sets"] or st["unknown_types"]:
                log(f"directory {rel!r}: problem={prob} parse={st}"); tot["problems"] += 1
            for c in ents:
                safe = c.name.replace("/", "_")
                rec(c, os.path.join(dpath, safe), rel + "/" + c.name, depth + 1)
            try:
                if e.mtime: os.utime(dpath, (e.mtime, e.mtime))
            except OSError:
                pass
        else:
            try:
                ds = os.lstat(dpath)
                if ds.st_size == e.size and abs(ds.st_mtime - e.mtime) < 2.5:
                    return
            except OSError:
                pass
            status, digest = extract_file(fs, e, dpath, log)
            tot["files"] += 1; tot["bytes"] += e.size
            if status != "OK": tot["problems"] += 1
            if manifest:
                manifest.write(f"{status}\t{e.size}\t{int(e.mtime)}\t{e.first}\t{digest}\t{rel}\n"); manifest.flush()
    try:
        rec(e, dest, src.rstrip("/"))
    except DeviceGone as x:
        print(json.dumps(tot)); log(f"STOPPED: {x} - run this again when the disk is back"); sys.exit(2)
    print(json.dumps(tot))
    sys.exit(1 if tot["problems"] else 0)


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    dev, cmd, args = sys.argv[1], sys.argv[2], sys.argv[3:]
    for p in args[:1] if cmd == "walk" else args[1:] if cmd == "extract" else ():          # what these two write
        if no_place(dev, p):
            print("refusing:", no_place(dev, p), flush=True); sys.exit(2)
    fs = ExFAT(dev)
    {"info": cmd_info, "ls": cmd_ls, "hexdump": cmd_hexdump, "probe": cmd_probe, "walk": cmd_walk, "extract": cmd_extract}[cmd](fs, args)


if __name__ == "__main__":
    main()
