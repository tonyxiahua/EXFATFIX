#!/usr/bin/env python3
"""Build a >16 TiB exFAT test scene inside a raw image, and score exfat-doctor's results against it.

  make_test_image.py build IMAGE --mode sim|live --expected OUT.json
  make_test_image.py score-report REPORT.json EXPECTED.json
  make_test_image.py score-extract DEST EXPECTED.json

How to get IMAGE (16 TiB + 64 GiB sparse file; only a few hundred MB are really used, on APFS):
  python3 -c "open('t.img','wb').truncate((1<<44)+(64<<30))"
  hdiutil attach -nomount -noautofsck -imagekey diskimage-class=CRawDiskImage t.img   -> /dev/diskN
  (check that /dev/diskN really is the image: diskutil info /dev/diskN -> Disk Image, same size)
  newfs_exfat -R -b 262144 -v T16 /dev/rdiskN ; hdiutil detach /dev/diskN

The script writes only into IMAGE.

sim  : the whole scene, including what macOS writes at the wrong (wrapped) place - for testing the
       checker and the extractor without mounting anything.
live : only what a correct exFAT driver (e.g. Windows) would have written.  The Mac-made folders are then
       created by the real macOS driver: mount the image, mkdir MacMade, mkdir Unreadable, create files in
       MacMade, unmount, then check.

The bug being modelled: the macOS exFAT driver reads and writes FOLDER contents that lie at or beyond byte
2^44 (16 TiB) of the partition at (position mod 2^44).  File contents are read and written correctly.
"""
import argparse, calendar, hashlib, json, os, random, struct, sys, time

TWO44 = 1 << 44


def name_hash(name, up):
    h = 0
    raw = name.encode('utf-16-le')
    for u in struct.unpack('<%dH' % (len(raw) // 2), raw):
        uc = up[u]
        for b in (uc & 0xFF, uc >> 8):
            h = ((((h & 1) << 15) | (h >> 1)) + b) & 0xFFFF
    return h


def set_checksum(buf):
    c = 0
    for i, b in enumerate(buf):
        if i in (2, 3):
            continue
        c = ((((c & 1) << 15) | (c >> 1)) + b) & 0xFFFF
    return c


def dos_ts(t):
    tm = time.gmtime(t)
    ts = ((tm.tm_year - 1980) << 25) | (tm.tm_mon << 21) | (tm.tm_mday << 16) | (tm.tm_hour << 11) | (tm.tm_min << 5) | (tm.tm_sec // 2)
    return ts, (tm.tm_sec % 2) * 100


def entry_set(name, up, is_dir=False, first=0, length=0, vdl=None, nofat=True, ctime=0, mtime=0):
    units = name.encode('utf-16-le')
    nchars = len(units) // 2
    nname = (nchars + 14) // 15
    sec = 1 + nname
    e = bytearray(32 * (1 + sec))
    e[0] = 0x85
    e[1] = sec
    struct.pack_into('<H', e, 4, 0x10 if is_dir else 0x20)
    cts, c10 = dos_ts(ctime)
    mts, m10 = dos_ts(mtime)
    struct.pack_into('<III', e, 8, cts, mts, mts)
    e[20], e[21], e[22], e[23], e[24] = c10, m10, 0x80, 0x80, 0x80     # UTC offsets valid, +0
    e[32] = 0xC0
    e[33] = 0x01 | (0x02 if (nofat and length > 0) else 0)
    e[35] = nchars
    struct.pack_into('<H', e, 36, name_hash(name, up))
    struct.pack_into('<Q', e, 40, length if vdl is None else vdl)
    struct.pack_into('<I', e, 52, first if length > 0 else 0)
    struct.pack_into('<Q', e, 56, length)
    for k in range(nname):
        o = 64 + 32 * k
        e[o] = 0xC1
        chunk = units[k * 30:(k + 1) * 30]
        e[o + 2:o + 2 + len(chunk)] = chunk
    struct.pack_into('<H', e, 2, set_checksum(e))
    return bytes(e)


class Image:
    def __init__(self, path):
        self.f = open(path, 'r+b')
        bs = self.read(0, 512)
        if bs[3:11] != b'EXFAT   ':
            sys.exit('not an exFAT image')
        self.fat_off, self.fat_len, self.heap_off, self.nclusters, self.root = struct.unpack_from('<IIIII', bs, 80)
        self.ss = 1 << bs[108]
        self.cs = self.ss << bs[109]
        self.heap_byte = self.heap_off * self.ss
        self.fat_byte = self.fat_off * self.ss
        if self.heap_byte % self.cs or TWO44 % self.cs:
            sys.exit('this builder needs the cluster heap aligned to the cluster size')
        self.D = TWO44 // self.cs                                   # cluster distance of the wrap
        self.line = 2 + -(-(TWO44 - self.heap_byte) // self.cs)     # first cluster at/after 2^44
        self.last = self.nclusters + 1
        root = self.read(self.coff(self.root), self.cs)
        self.root_free = None
        self.bitmap_first = self.bitmap_len = self.up_first = self.up_len = None
        for i in range(0, self.cs, 32):
            t = root[i]
            if t == 0x81:
                self.bitmap_first, self.bitmap_len = struct.unpack_from('<IQ', root, i + 20)
            elif t == 0x82:
                self.up_first, self.up_len = struct.unpack_from('<IQ', root, i + 20)
            elif t == 0x00:
                self.root_free = i // 32
                break
        raw = self.read(self.coff(self.up_first), self.up_len)
        vals = struct.unpack('<%dH' % (len(raw) // 2), raw[:len(raw) // 2 * 2])
        self.up = list(range(65536))
        i = idx = 0
        while i < len(vals) and idx < 65536:
            if vals[i] == 0xFFFF and i + 1 < len(vals):
                idx += vals[i + 1]
                i += 2
            else:
                self.up[idx] = vals[i]
                idx += 1
                i += 1

    def read(self, off, n):
        self.f.seek(off)
        return self.f.read(n)

    def write(self, off, data):
        self.f.seek(off)
        self.f.write(data)

    def coff(self, c):
        return self.heap_byte + (c - 2) * self.cs

    def wrapped(self, c):
        w = self.coff(c) % TWO44
        return None if w < self.heap_byte else (w - self.heap_byte) // self.cs + 2

    def set_bits(self, start, count, value=True):
        a, b = start - 2, start - 2 + count          # bit range [a, b)
        base = self.coff(self.bitmap_first)
        while a < b and a % 8:
            self._bit(base, a, value)
            a += 1
        while b > a and b % 8:
            b -= 1
            self._bit(base, b, value)
        if b > a:
            fill = b'\xff' if value else b'\x00'
            pos, n = a // 8, (b - a) // 8
            while n:
                k = min(n, 1 << 22)
                self.write(base + pos, fill * k)
                pos += k
                n -= k

    def _bit(self, base, bit, value):
        o = base + bit // 8
        v = self.read(o, 1)[0]
        v = (v | (1 << (bit % 8))) if value else (v & ~(1 << (bit % 8)) & 0xFF)
        self.write(o, bytes([v]))

    def fat_chain(self, clusters):
        for i, c in enumerate(clusters):
            nxt = clusters[i + 1] if i + 1 < len(clusters) else 0xFFFFFFFF
            self.write(self.fat_byte + 4 * c, struct.pack('<I', nxt))

    def add_root(self, blob):
        self.write(self.coff(self.root) + 32 * self.root_free, blob)
        self.root_free += len(blob) // 32


def sha(b):
    return hashlib.sha256(b).hexdigest()


def build(args):
    im = Image(args.image)
    sim = args.mode == 'sim'
    up, D, cs = im.up, im.D, im.cs
    rnd = random.Random(20261208)
    T0 = calendar.timegm((2025, 5, 11, 9, 30, 0))        # "made on Windows"
    T1 = calendar.timegm((2026, 10, 29, 21, 15, 4))      # "made on the Mac"
    exp = {'mode': args.mode, 'clusterSize': cs, 'line': im.line, 'hidden': {}, 'macOnly': {}, 'wrap': {},
           'high': {}, 'skipForCopy': [], 'orphanClusters': 0}
    sysend = max(im.root, im.up_first, im.bitmap_first + -(-im.bitmap_len // cs) - 1)
    if sysend >= 37:
        sys.exit('unexpected layout: system structures end at cluster %d' % sysend)

    def data_at(first, blob):
        im.write(im.coff(first), blob)

    def nclus(n):
        return max(1, -(-n // cs))

    # ---- low area (clusters below the line: the Mac handles everything here correctly) ----
    FSEV, LOWTXT, VA, VB = 37, 38, 40, 48
    im.add_root(entry_set('.metadata_never_index', up, mtime=T0, ctime=T0))
    im.add_root(entry_set('.fseventsd', up, is_dir=True, first=FSEV, length=cs, ctime=T0, mtime=T0))
    im.write(im.coff(FSEV), entry_set('no_log', up, ctime=T0, mtime=T0))
    im.set_bits(FSEV, 1)
    low = b'normal file below the 16 TiB line\n' * 30
    im.add_root(entry_set('normal_low.txt', up, first=LOWTXT, length=len(low), ctime=T0, mtime=T0))
    data_at(LOWTXT, low)
    im.set_bits(LOWTXT, 1)
    va = bytearray(rnd.randbytes(8 * cs))
    va[3 * cs:4 * cs] = bytes(cs)          # a zero-filled stretch (padding inside a video file)
    va[4 * cs] = 0x47                       # make sure what follows does not look like a folder entry
    im.add_root(entry_set('victim_A.mp4', up, first=VA, length=len(va), ctime=T0, mtime=T0))
    data_at(VA, bytes(va))
    im.set_bits(VA, 8)
    vb = rnd.randbytes(8 * cs - 4321)
    im.add_root(entry_set('victim_B.mp4', up, first=VB, length=len(vb), ctime=T0, mtime=T0))
    data_at(VB, vb)
    im.set_bits(VB, 8)
    exp['victimA_sha_before'] = sha(bytes(va))

    # ---- filler: reserve everything up to just past the line, so new folders land beyond 16 TiB ----
    MACMADE, UNREAD = D + 43, D + 44
    if sim:
        F1, BZ, F2_END = 64, im.line + 286, D + 35
        fillers = [('filler1.bin', F1, BZ - F1), ('filler2.bin', BZ + 1, F2_END - BZ)]
    else:
        fillers = [('filler.bin', 56, MACMADE - 56)]
    for name, first, count in fillers:
        im.add_root(entry_set(name, up, first=first, length=count * cs, vdl=0, ctime=T0, mtime=T0))
        im.set_bits(first, count)
    exp['fillers'] = [[n, f, c] for n, f, c in fillers]

    # ---- a folder written correctly beyond the line (e.g. by Windows): the Mac cannot see its files ----
    FW = D + 136                         # wraps to cluster 136, inside the filler: zeros -> the Mac shows it empty
    im.add_root(entry_set('FromWindows', up, is_dir=True, first=FW, length=cs, ctime=T0, mtime=T0))
    im.set_bits(FW, 1)
    fw_entries = []

    def hidden_file(path, name, first, size, vdl=None, chain=None, t=T0):
        blob = bytearray(rnd.randbytes(size))
        if chain:
            for i, c in enumerate(chain):
                im.write(im.coff(c), bytes(blob[i * cs:(i + 1) * cs]))
                im.set_bits(c, 1)
            im.fat_chain(chain)
        elif size:
            data_at(first, bytes(blob))
            im.set_bits(first, nclus(size))
        content = bytes(blob)
        if vdl is not None:
            content = content[:vdl] + bytes(size - vdl)
        exp['hidden'][path] = {'size': size, 'sha256': sha(content), 'mtime': t}
        return entry_set(name, up, first=(chain[0] if chain else first), length=size, vdl=vdl,
                         nofat=not chain, ctime=t, mtime=t)

    fw_entries.append(hidden_file('FromWindows/clip1.mov', 'clip1.mov', D + 137, 12 * cs - 12345))
    fw_entries.append(hidden_file('FromWindows/clip2.mov', 'clip2.mov', 0, 6 * cs - 1000,
                                  chain=[D + 156, D + 157, D + 166, D + 167, D + 176, D + 177]))
    fw_entries.append(hidden_file('FromWindows/partial.bin', 'partial.bin', D + 180, 4 * cs, vdl=300000))
    fw_entries.append(hidden_file('FromWindows/empty.txt', 'empty.txt', 0, 0))
    SUB = D + 186
    fw_entries.append(entry_set('Sub', up, is_dir=True, first=SUB, length=cs, ctime=T0, mtime=T0))
    im.set_bits(SUB, 1)
    exp['hidden']['FromWindows/Sub'] = {'dir': True}
    im.write(im.coff(SUB), hidden_file('FromWindows/Sub/deep.jpg', 'deep.jpg', D + 187, 700000))
    fw_entries.append(hidden_file('FromWindows/中文 视频.mp4', '中文 视频.mp4', D + 196, 100000))
    longname = 'a_very_long_file_name_for_testing_names.r3d'
    fw_entries.append(hidden_file('FromWindows/' + longname, longname, D + 197, 5000))
    im.write(im.coff(FW), b''.join(fw_entries))
    exp['high']['FromWindows'] = {'mac': 'empty'}
    exp['high']['FromWindows/Sub'] = {}
    exp['wrap']['FromWindows'] = {'verdict': 'fileUntouched'}
    exp['wrap']['FromWindows/Sub'] = {'verdict': 'fileUntouched'}

    if sim:
        # ---- what macOS did (simulated): folders made on the Mac beyond the line ----
        def mac_dir(name, cluster):
            im.add_root(entry_set(name, up, is_dir=True, first=cluster, length=cs, ctime=T1, mtime=T1))
            im.set_bits(cluster, 1)                              # its true cluster stays zero

        ALIAS, MACFREE, SUBMAC = D + 37, D + 58, D + 66
        mac_dir('MacAlias', ALIAS)        # wraps onto .fseventsd: the Mac shows .fseventsd's contents
        mac_dir('MacMade', MACMADE)       # wraps into victim_A's zero stretch: the Mac wrote its entries there
        mac_dir('Unreadable', UNREAD)     # wraps into victim_A's random data: error -50 on the Mac
        mac_dir('MacFree', MACFREE)       # wraps into free space
        mac_dir('BootZone', BZ)           # wraps into the FAT
        im.set_bits(BZ, 1)
        # files made on the Mac inside MacMade: data written correctly beyond the line, entries at the wrong place
        intact = rnd.randbytes(4 * cs - 777)
        data_at(D + 45, intact)
        im.set_bits(D + 45, 4)
        lost = rnd.randbytes(2 * cs)
        data_at(D + 49, lost)            # later reused by reused_by_later.bin (below)
        freed = rnd.randbytes(2 * cs - 5)
        data_at(D + 51, freed)           # bits left clear: as if a repair freed them
        sub = rnd.randbytes(1000)
        data_at(D + 67, sub)
        im.set_bits(D + 67, 1)
        im.set_bits(SUBMAC, 1)
        mm = (entry_set('mac_intact.mov', up, first=D + 45, length=len(intact), ctime=T1, mtime=T1)
              + entry_set('mac_lost.jpg', up, first=D + 49, length=len(lost), ctime=T1, mtime=T1)
              + entry_set('mac_free.mp4', up, first=D + 51, length=len(freed), ctime=T1, mtime=T1)
              + entry_set('mac_empty.txt', up, ctime=T1, mtime=T1)
              + entry_set('SubMac', up, is_dir=True, first=SUBMAC, length=cs, ctime=T1, mtime=T1))
        im.write(im.coff(im.wrapped(MACMADE)), mm)
        im.write(im.coff(im.wrapped(SUBMAC)), entry_set('subfile.txt', up, first=D + 67, length=1000, ctime=T1, mtime=T1))
        infree = rnd.randbytes(3000)
        data_at(D + 59, infree)
        im.set_bits(D + 59, 1)
        im.write(im.coff(im.wrapped(MACFREE)), entry_set('mac_in_free.txt', up, first=D + 59, length=3000, ctime=T1, mtime=T1))
        reused = rnd.randbytes(2 * cs)
        data_at(D + 49, reused)
        im.set_bits(D + 49, 2)
        im.add_root(entry_set('reused_by_later.bin', up, first=D + 49, length=len(reused), ctime=T1, mtime=T1))

        exp['high'].update({'MacAlias': {'mac': 'entries'}, 'MacMade': {'mac': 'entries'},
                            'Unreadable': {'mac': 'unreadable'}, 'MacFree': {'mac': 'entries'},
                            'BootZone': {'mac': 'empty'}, 'MacMade/SubMac': {'mac': 'entries'}})
        exp['wrap'].update({
            'MacAlias': {'verdict': 'aliasDirectory', 'owner': '.fseventsd'},
            'MacMade': {'verdict': 'fileOverwritten', 'owner': 'victim_A.mp4', 'offset': 3 * cs, 'length': len(mm)},
            'Unreadable': {'verdict': 'fileUntouched', 'owner': 'victim_A.mp4'},
            'MacFree': {'verdict': 'freeWithEntries'},
            'BootZone': {'verdict': 'beforeHeap'},
            'MacMade/SubMac': {'verdict': 'fileOverwritten', 'owner': 'filler1.bin', 'offset': (im.wrapped(SUBMAC) - 64) * cs, 'length': 96},
        })
        exp['macOnly'] = {'MacAlias/no_log': 'empty', 'MacMade/mac_intact.mov': 'intact',
                          'MacMade/mac_lost.jpg': 'overwritten', 'MacMade/mac_free.mp4': 'unprotected',
                          'MacMade/mac_empty.txt': 'empty', 'MacMade/SubMac': 'folder',
                          'MacMade/SubMac/subfile.txt': 'intact', 'MacFree/mac_in_free.txt': 'intact'}
        exp['skipForCopy'] = ['MacMade/mac_lost.jpg']
        exp['orphanClusters'] = 4 + 1 + 1 + 1
    im.f.flush()
    os.fsync(im.f.fileno())
    json.dump(exp, open(args.expected, 'w'), ensure_ascii=False, indent=1)
    print('built %s scene: line cluster %d, wrap distance %d clusters, %d hidden items' % (args.mode, im.line, D, len(exp['hidden'])))


class Score:
    def __init__(self):
        self.bad = 0
        self.good = 0

    def eq(self, what, got, want):
        if got == want:
            self.good += 1
        else:
            self.bad += 1
            print('  MISMATCH %s: got %r, expected %r' % (what, got, want))

    def done(self):
        print('score: %d checks passed, %d failed' % (self.good, self.bad))
        sys.exit(1 if self.bad else 0)


def score_report(args):
    r = json.load(open(args.report))
    e = json.load(open(args.expected))
    s = Score()
    high = {h['path']: h for h in r['highDirectories']}
    s.eq('high folders', sorted(high), sorted(e['high']))
    for p, want in e['high'].items():
        if 'mac' in want and p in high:
            s.eq('Mac listing of ' + p, high[p]['macListing'], want['mac'])
    wrap = {w['dirPath']: w for w in r['wrapFindings']}
    for p, want in e['wrap'].items():
        w = wrap.get(p)
        if w is None:
            s.eq('wrap finding for ' + p, None, want['verdict'])
            continue
        s.eq('verdict of ' + p, w['verdict'], want['verdict'])
        if 'owner' in want:
            s.eq('owner of ' + p, w.get('ownerPath'), want['owner'])
        if 'offset' in want:
            s.eq('damage offset in ' + p, w.get('damageOffset'), want['offset'])
            s.eq('damage length in ' + p, w.get('damageLength'), want['length'])
    mo = {m['path']: m['status'] for m in r['macOnly']}
    s.eq('Mac-only items', mo, e['macOnly'])
    hid = {h['path']: h for h in r['hidden']}
    s.eq('hidden items', sorted(hid), sorted(e['hidden']))
    for p, want in e['hidden'].items():
        if p in hid and 'size' in want:
            s.eq('size of hidden ' + p, hid[p]['size'], want['size'])
    s.eq('skip list', sorted(r['skipForCopy']), sorted(e['skipForCopy']))
    c = r['consistency']
    s.eq('orphan clusters', c['orphanClusters'], e['orphanClusters'])
    s.eq('crosslinked clusters', c['crosslinkedClusters'], 0)
    s.eq('unallocated references', c['unallocatedReferences'], 0)
    s.eq('walk problems', len(r['walkProblems']), 0)
    s.eq('line cluster', r['lineCluster'], e['line'])
    s.done()


def score_extract(args):
    e = json.load(open(args.expected))
    s = Score()
    for p, want in e['hidden'].items():
        f = os.path.join(args.dest, p)
        if want.get('dir'):
            s.eq('folder ' + p, os.path.isdir(f), True)
            continue
        if not os.path.isfile(f):
            s.eq('file ' + p, 'missing', 'present')
            continue
        h = hashlib.sha256()
        with open(f, 'rb') as fh:
            for b in iter(lambda: fh.read(1 << 20), b''):
                h.update(b)
        s.eq('sha256 of ' + p, h.hexdigest(), want['sha256'])
        s.eq('mtime of ' + p, int(os.stat(f).st_mtime), want['mtime'])
    s.done()


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build')
    b.add_argument('image')
    b.add_argument('--mode', choices=['sim', 'live'], required=True)
    b.add_argument('--expected', required=True)
    r = sub.add_parser('score-report')
    r.add_argument('report')
    r.add_argument('expected')
    x = sub.add_parser('score-extract')
    x.add_argument('dest')
    x.add_argument('expected')
    a = ap.parse_args()
    {'build': build, 'score-report': score_report, 'score-extract': score_extract}[a.cmd](a)


if __name__ == '__main__':
    main()
