# my own writer of exFAT image files (second opinion; written from the exFAT specification, not from the first reviewer's)
import struct, datetime, os
def _sum16(b, skip=()):
    s = 0
    for i, x in enumerate(b):
        if i in skip: continue
        s = ((s << 15 | s >> 1) & 0xFFFF) + x & 0xFFFF
    return s
def _sum32(b, skip=()):
    s = 0
    for i, x in enumerate(b):
        if i in skip: continue
        s = ((s << 31 | s >> 1) & 0xFFFFFFFF) + x & 0xFFFFFFFF
    return s
def _stamp(t):
    d = datetime.datetime.utcfromtimestamp(t); return (d.year - 1980) << 25 | d.month << 21 | d.day << 16 | d.hour << 11 | d.minute << 5 | d.second // 2
UPCASE = b''.join(struct.pack('<H', i - 32 if 97 <= i <= 122 else i) for i in range(128))            # enough for ASCII; the tool only needs its place
def ent(name, *, cluster=0, size=0, folder=False, chain=False, valid=None, t=1700000000, spoil=0, raw_flags=None, deleted=False):
    'one entry set: File, Stream Extension, File Name...'
    u = name.encode('utf-16-le'); parts = [u[i:i + 30].ljust(30, b'\0') for i in range(0, len(u), 30)]
    st = _stamp(t); fl = raw_flags if raw_flags is not None else (1 if chain or not size else 3)
    f = struct.pack('<BBHHHIIIBBBBB7x', 0x85, 1 + len(parts), 0, 0x10 if folder else 0x20, 0, st, st, st, 0, 0, 0x80, 0x80, 0x80)
    s = struct.pack('<BBBBHHQIIQ', 0xC0, fl, 0, len(u) // 2, _sum16(u.upper()), 0, size if valid is None else valid, 0, cluster, size)
    b = bytearray(f + s + b''.join(b'\xC1\0' + p for p in parts)); b[2:4] = struct.pack('<H', _sum16(b, (2, 3)) ^ spoil)
    if deleted:
        for i in range(0, len(b), 32): b[i] &= 0x7F
    return bytes(b)
class Vol:
    def __init__(self, path, size=64 << 20, cs=32768, rootclusters=1, label='MINE'):
        self.p = path; self.cs = cs; self.size = size; self.f = open(path, 'x+b'); self.f.truncate(size)
        self.fatsec = 128; n = size // cs; self.fatlen = ((n + 2) * 4 + 511) // 512; hs = self.fatsec + self.fatlen; k = cs // 512; self.heapsec = (hs + k - 1) // k * k
        self.n = (size - self.heapsec * 512) // cs; self.used = set(); self.bits = None; self.free = 2; self.kids = []; self.label = label
        nb = ((self.n + 7) // 8 + cs - 1) // cs
        self.bmc = self.take(nb); self.upc = self.take(1); self.rootc = self.take(rootclusters); self.rootn = rootclusters
        self.link(range(self.bmc, self.bmc + nb)); self.link([self.upc]); self.link(range(self.rootc, self.rootc + rootclusters)); self.put(self.upc, UPCASE)
        self.fat(0, 0xFFFFFFF8); self.fat(1, 0xFFFFFFFF)
    def at(self, c): return self.heapsec * 512 + (c - 2) * self.cs
    def put(self, c, data, off=0): self.f.seek(self.at(c) + off); self.f.write(data)
    def fat(self, c, v): self.f.seek(self.fatsec * 512 + 4 * c); self.f.write(struct.pack('<I', v))
    def link(self, cl, end=0xFFFFFFFF):
        cl = list(cl)
        for a, b in zip(cl, cl[1:] + [end]): self.fat(a, b)
    def take(self, n=1, at=None):
        c = self.free if at is None else at
        if at is None: self.free += n
        self.used.add((c, n)); return c
    def need(self, size): return max(1, -(-size // self.cs))
    def file(self, name, data, chain=False, **k):
        n = self.need(len(data)); c = self.take(n); self.put(c, data); self.last = c
        if chain: self.link(range(c, c + n))
        return ent(name, cluster=c, size=len(data), chain=chain, **k)
    def folder(self, name, inside, chain=True, clusters=None, **k):
        n = clusters or self.need(len(inside)); c = self.take(n); self.put(c, inside); self.last = c
        if chain: self.link(range(c, c + n))
        return ent(name, cluster=c, size=n * self.cs, folder=True, chain=chain, **k)
    def root(self, *e): self.kids += e
    def line(self): return (2 ** 44 - self.heapsec * 512 + self.cs - 1) // self.cs + 2                 # first cluster at or beyond 16 TiB
    def mac(self, c): w = self.at(c) % 2 ** 44; assert (w - self.heapsec * 512) % self.cs == 0, 'not aligned'; return (w - self.heapsec * 512) // self.cs + 2
    def done(self, rootlead=b''):
        L = self.label.encode('utf-16-le'); nb = (self.n + 7) // 8
        lead = struct.pack('<BB22s8x', 0x83, len(L) // 2, L) + struct.pack('<BB18xIQ', 0x81, 0, self.bmc, nb) + struct.pack('<B3xI12xIQ', 0x82, _sum32(UPCASE), self.upc, len(UPCASE))
        d = lead + rootlead + b''.join(self.kids); assert len(d) <= self.rootn * self.cs, 'root too small'; self.put(self.rootc, d)
        b = bytearray(512); b[0:11] = b'\xEB\x76\x90EXFAT   '; struct.pack_into('<QQIIIIIIHHBBBBB', b, 64, 0, self.size // 512, self.fatsec, self.fatlen, self.heapsec, self.n, self.rootc, 0xCAFE1234, 0x100, 0, 9, (self.cs // 512).bit_length() - 1, 1, 0x80, 50); b[510:512] = b'\x55\xAA'
        boot = bytes(b) + (bytes(510) + b'\x55\xAA') * 8 + bytes(1024); boot += struct.pack('<I', _sum32(boot, (106, 107, 112))) * 128
        for s in (0, 12): self.f.seek(s * 512); self.f.write(boot)
        # the bitmap: only the bytes that are not zero
        by = {}
        for c, n in self.used:
            for x in range(c - 2, c - 2 + n): by[x >> 3] = by.get(x >> 3, 0) | 1 << (x & 7)
        ba = self.at(self.bmc)
        for k, v in by.items(): self.f.seek(ba + k); self.f.write(bytes([v]))
        self.f.flush(); self.f.close(); return self.p
