"""Builds a virtual exFAT disk of 18 TB with the same geometry as the real ones (256 KiB clusters, the 16 TiB line at
cluster 67,107,458) as a small *.vimg file that vv.dylib turns back into the huge disk.  Written from the exFAT
specification; nothing is shared with the first reviewer's scripts and the toolkit's code under test is not changed."""
import hashlib, os, random, struct, time

CS = 262144
SEC = 512
FATOFF = 32768 * SEC
FATLEN = 688128 * SEC
HEAP = 720896 * SEC
LINE = 1 << 44
PAGE = 4096
T0 = 1780000000
ZONE = 0x80                                                 # 0: the dates do not say in which time zone they were written


def rnd(seed, n):
    return random.Random("v2:" + str(seed)).randbytes(n)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def _time(t):
    g = time.gmtime(t)
    return (g.tm_year - 1980) << 25 | g.tm_mon << 21 | g.tm_mday << 16 | g.tm_hour << 11 | g.tm_min << 5 | g.tm_sec // 2


def entry(name, first, size, isdir=False, nofat=False, t=T0, spoil=0):
    u = name.encode("utf-16-le")
    names = [u[i:i + 30] for i in range(0, len(u), 30)]
    b = bytearray()
    b += struct.pack("<BBHHHIIIBBBBB7x", 0x85, 1 + len(names), 0, 0x10 if isdir else 0x20, 0, _time(t), _time(t), _time(t), 0, 0, ZONE, ZONE, ZONE)
    flags = 1 | (2 if nofat else 0)
    b += struct.pack("<BBBBHHQIIQ", 0xC0, flags, 0, len(u) // 2, 0, 0, size, 0, first, size)
    for p in names:
        b += b"\xC1\x00" + p.ljust(30, b"\0")
    assert len(b) % 32 == 0
    c = 0
    for i, x in enumerate(b):
        if i not in (2, 3):
            c = ((c & 1) << 15 | c >> 1) + x & 0xFFFF
    b[2:4] = struct.pack("<H", c ^ spoil)
    return bytes(b)


class VDisk:
    def __init__(self, label, serial, clusters=(1 << 26) + 1_500_000):
        self.n = clusters
        self.size = HEAP + clusters * CS
        self.pages = {}
        self.label, self.serial = label, serial
        self.bits = {}
        self.fat = {0: 0xFFFFFFF8, 1: 0xFFFFFFFF}
        self.line = 2 + (LINE - HEAP + CS - 1) // CS          # first cluster at or beyond 16 TiB
        self.low_next = 2
        self.high_next = (1 << 26) + 5000                       # wraps to cluster 5000...
        self.bitmap_len = (clusters + 7) // 8
        self.bitmap = self.alloc(-(-self.bitmap_len // CS), chain=True)
        self.upcase = self.alloc(1, chain=True)
        self.rootc = self.alloc(1, chain=True)
        self.root = []
        self.files = {}                                         # path -> (sha, size) of the true content

    def off(self, c):
        return HEAP + (c - 2) * CS

    def wrapped(self, c):
        return c - (1 << 26)

    def write(self, at, data):
        i = 0
        while i < len(data):
            p, o = divmod(at + i, PAGE)
            k = min(PAGE - o, len(data) - i)
            pg = self.pages.get(p)
            if pg is None:
                pg = self.pages[p] = bytearray(PAGE)
            pg[o:o + k] = data[i:i + k]
            i += k

    def put(self, c, data):
        self.write(self.off(c), data)

    def put_mac(self, c, data):
        """what the Mac's driver writes into folder cluster c: it lands 16 TiB too low"""
        assert self.off(c) >= LINE
        self.write(self.off(c) - LINE, data)

    def mark(self, c, used=True):
        self.bits[c] = used

    def chain(self, cl):
        for i, c in enumerate(cl):
            self.fat[c] = cl[i + 1] if i + 1 < len(cl) else 0xFFFFFFFF

    def alloc(self, n, high=False, chain=False):
        if high:
            a = self.high_next; self.high_next += n
        else:
            a = self.low_next; self.low_next += n
        for c in range(a, a + n):
            self.mark(c)
        if chain:
            self.chain(list(range(a, a + n)))
        return a

    def file(self, path, data, high=False, t=T0):
        """stores a file's content, returns its folder entry"""
        n = -(-len(data) // CS)
        a = self.alloc(n, high) if n else 0
        if n:
            self.put(a, data)
        self.files[path] = (sha(data), len(data))
        return entry(os.path.basename(path), a, len(data), nofat=True, t=t)

    def save(self, path):
        root = bytearray()
        u = self.label.encode("utf-16-le")
        root += bytes([0x83, len(u) // 2]) + u.ljust(30, b"\0")
        root += b"\x81\x00" + bytes(18) + struct.pack("<IQ", self.bitmap, self.bitmap_len)
        root += b"\x82\x00" + bytes(2) + bytes(4) + bytes(12) + struct.pack("<IQ", self.upcase, 5836)
        root += b"".join(self.root)
        self.put(self.rootc, bytes(root))
        for c, used in self.bits.items():
            at = self.off(self.bitmap) + (c - 2) // 8
            p, o = divmod(at, PAGE)
            pg = self.pages.setdefault(p, bytearray(PAGE))
            if used:
                pg[o] |= 1 << ((c - 2) & 7)
            else:
                pg[o] &= ~(1 << ((c - 2) & 7))
        for c, v in self.fat.items():
            self.write(FATOFF + 4 * c, struct.pack("<I", v))
        b = bytearray(512)
        b[0:11] = b"\xEB\x76\x90EXFAT   "
        struct.pack_into("<QQIIIII", b, 64, 0, self.size // SEC, FATOFF // SEC, FATLEN // SEC, HEAP // SEC, self.n, self.rootc)
        struct.pack_into("<IHHBBBBB", b, 100, self.serial, 0x100, 0, 9, 9, 1, 0x80, 50)
        b[510:512] = b"\x55\xAA"
        self.write(0, bytes(b))
        ps = sorted(self.pages)
        segs, blob = [], bytearray()
        for p in ps:
            if segs and segs[-1][0] + segs[-1][1] == p * PAGE:
                segs[-1][1] += PAGE
            else:
                segs.append([p * PAGE, PAGE, len(blob)])
            blob += self.pages[p]
        head = 24 + 24 * len(segs)
        with open(path, "wb") as f:
            f.write(b"VIMG0001" + struct.pack("<IIQ", len(segs), 0, self.size))
            for v, n, o in segs:
                f.write(struct.pack("<QQQ", v, n, head + o))
            f.write(blob)
        return path


def tree(root, files, t=T0):
    """what the Mac shows of a disk, as an ordinary folder"""
    for rel, data in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if data is None:
            os.makedirs(p, exist_ok=True)
            continue
        with open(p, "wb") as f:
            f.write(data)
        os.utime(p, (t, t))
