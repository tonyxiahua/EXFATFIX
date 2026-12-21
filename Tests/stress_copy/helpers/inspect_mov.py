import os, struct, sys
def boxes(f, start, end):
    pos = start
    while pos + 8 <= end:
        f.seek(pos); h = f.read(16)
        if len(h) < 8: break
        size, typ = struct.unpack('>I4s', h[:8]); hl = 8
        if size == 1: size = struct.unpack('>Q', h[8:16])[0]; hl = 16
        elif size == 0: size = end - pos
        yield typ.decode('latin1'), pos, size, hl
        if size < 8: break
        pos += size
def find(f, s, e, path):
    for t, p, sz, hl in boxes(f, s, e):
        if t == path[0]:
            if len(path) == 1: return p, sz, hl
            return find(f, p + hl, p + sz, path[1:])
    return None
p = sys.argv[1]
size = os.path.getsize(p)
f = open(p, 'rb')
print(os.path.basename(p), 'size', size)
for t, pp, sz, hl in boxes(f, 0, size): print('  top', t, pp, sz, 'end', pp + sz, '(beyond EOF by %d)' % (pp + sz - size) if pp + sz > size else '')
mv = find(f, 0, size, ['moov'])
if not mv: sys.exit()
for t, pp, sz, hl in boxes(f, mv[0] + mv[2], mv[0] + mv[1]):
    if t != 'trak': continue
    hd = find(f, pp + 8, pp + sz, ['mdia', 'hdlr']); f.seek(hd[0] + 16); htype = f.read(4)
    stbl = find(f, pp + 8, pp + sz, ['mdia', 'minf', 'stbl'])
    s0, s1 = stbl[0] + 8, stbl[0] + stbl[1]
    sd = find(f, s0, s1, ['stsd']); f.seek(sd[0]); sdb = f.read(min(sd[1], 200))
    codec = sdb[20:24]
    info = ''
    if htype == b'soun':
        ver = struct.unpack('>H', sdb[16 + 8 + 8:16 + 8 + 10])[0]
        ch, ss, cid, pk = struct.unpack('>HHhH', sdb[16 + 8 + 16:16 + 8 + 24])
        info = 'sound v%d ch %d bits %d cid %d' % (ver, ch, ss, cid)
        if ver == 1:
            spp, bpp, bpf, bps = struct.unpack('>IIII', sdb[16 + 8 + 28:16 + 8 + 44]); info += ' v1 spp %d bpp %d bpf %d bps %d' % (spp, bpp, bpf, bps)
        if ver == 2:
            v = sdb[16 + 8 + 28:16 + 8 + 64]
            sz2, rate, chs, always, bpc, flags, bpp, lpf = struct.unpack('>IdIIIIII', v[:36]); info += ' v2 rate %g ch %d bits %d flags %d bytesPerPacket %d framesPerPacket %d' % (rate, chs, bpc, flags, bpp, lpf)
    sz = find(f, s0, s1, ['stsz']); f.seek(sz[0] + 12); cs_, cnt = struct.unpack('>II', f.read(8))
    sc = find(f, s0, s1, ['stsc']); f.seek(sc[0] + 12); n = struct.unpack('>I', f.read(4))[0]; stsc = [struct.unpack('>III', f.read(12)) for _ in range(n)]
    co = find(f, s0, s1, ['co64']) or find(f, s0, s1, ['stco'])
    f.seek(co[0] + 4); ctype = f.read(4); f.seek(co[0] + 12); m = struct.unpack('>I', f.read(4))[0]
    fmt, w = ('>Q', 8) if ctype == b'co64' else ('>I', 4)
    offs = [struct.unpack(fmt, f.read(w))[0] for _ in range(m)]
    print('  trak', htype, codec, info, '| stsz const', cs_, 'count', cnt, '| stsc', stsc[:3], '...', len(stsc), '| chunks', m, 'last offs', offs[-3:], 'max', max(offs))
