# random damage to small exFAT images; looks for crashes and hangs of check and extract (nothing is mounted)
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
import concurrent.futures as cf
EXES = os.environ['EXES'].split(':'); N = int(os.environ.get('N', '300')); SEED = int(os.environ.get('SEED', '1')); W = C + '/fuzz/' + time.strftime('%H%M%S') + '_%d' % SEED; os.makedirs(W)
rnd = random.Random(99); v = Vol(W + '/base.img', size=4 << 20, cs=4096, rootclusters=2); truth = {}; sets = []
def f(d, n, size, **k): data = rnd.randbytes(size); truth[(d + '/' if d else '') + n] = data; return v.file(n, data, **k)
sub = v.folder('Sub', b''.join(f('DCIM/Sub', 's%d.mov' % i, 9000, chain=i % 2 == 0) for i in range(6)), chain=False); subc = v.last
dc = v.folder('DCIM', sub + b''.join(f('DCIM', 'IMG_%03d a rather long name for this one.JPG' % i, 300 + i * 77, chain=i % 3 == 0) for i in range(60)) + ent('old.jpg', cluster=40, size=500, deleted=True), chain=True); dcc = v.last
v.root(dc, f('', 'clip.mov', 60000, chain=True), f('', 'contig.mov', 50000), ent('empty.txt'), v.folder('Empty', bytes(64)), f('', 'x' * 200 + '.txt', 1234)); v.done()
BASE = rd(W + '/base.img'); dirs = [(v.at(v.rootc), 2 * 4096), (v.at(dcc), v.need(len(sub) + 60 * 160) * 4096), (v.at(subc), 4096)]; FAT = v.fatsec * 512; BM = v.at(v.bmc); LAST = v.n + 1
say('clusters', v.n, 'used', v.free)
def resum(b, o):
    n = b[o + 1]; e = o + 32 * (n + 1); b[o + 2:o + 4] = struct.pack('<H', _sum16(b[o:e], (2, 3)))
def mutate(r):
    b = bytearray(BASE); what = []
    allsets = [o for s, n in dirs for o in range(s, s + n, 32) if b[o] == 0x85]
    for _ in range(r.choice((1, 1, 1, 2, 3, 6))):
        k = r.random()
        if k < 0.45:
            o = r.choice(allsets); fld = r.choice(('first', 'first', 'size', 'size', 'valid', 'flags', 'count', 'namelen', 'attr', 'byte', 'type', 'date'))
            big = r.choice((0, 1, 2, 3, LAST, LAST + 1, LAST - 1, 2 ** 31, 2 ** 32 - 1, 2 ** 32 - 9, r.randrange(2, LAST), v.rootc, dcc, subc))
            L = r.choice((0, 1, 4095, 4096, 4097, 2 ** 31, 2 ** 32, 2 ** 40, 2 ** 62, 2 ** 63 - 1, 2 ** 63, 2 ** 63 + 1, 2 ** 64 - 1, 2 ** 64 - 4096, 2 ** 64 - 5000, r.randrange(1 << 22), r.getrandbits(64)))
            if fld == 'first': struct.pack_into('<I', b, o + 32 + 20, big); what.append(('first', big))
            elif fld == 'size': struct.pack_into('<Q', b, o + 32 + 24, L); what.append(('size', L))
            elif fld == 'valid': struct.pack_into('<Q', b, o + 32 + 8, L); what.append(('valid', L))
            elif fld == 'flags': b[o + 33] = r.randrange(256); what.append(('flags', b[o + 33]))
            elif fld == 'count': b[o + 1] = r.choice((0, 1, 2, 3, 17, 18, 19, 255)); what.append(('count', b[o + 1]))
            elif fld == 'namelen': b[o + 35] = r.choice((0, 1, 15, 16, 255)); what.append(('namelen', b[o + 35]))
            elif fld == 'attr': b[o + 4] = r.choice((0, 0x10, 0x20, 0x30, 0xFF)); what.append(('attr', b[o + 4]))
            elif fld == 'type': b[o + 32 * r.randrange(0, 3)] = r.choice((0, 5, 0x40, 0x41, 0x80, 0x81, 0x82, 0x83, 0x85, 0xA0, 0xC0, 0xC1, 0xE0, 0xE1, 0xFF)); what.append(('type',))
            elif fld == 'date': struct.pack_into('<I', b, o + r.choice((8, 12, 16)), r.choice((0, 2 ** 32 - 1, r.getrandbits(32)))); what.append(('date',))
            else: q = o + r.randrange(32 * (b[o + 1] + 1)); b[q] = r.randrange(256); what.append(('byte', q - o))
            if r.random() < 0.75 and b[o] == 0x85 and o + 32 * (b[o + 1] + 1) < len(b): resum(b, o); what[-1] += ('resum',)
        elif k < 0.7:
            c = r.randrange(0, min(LAST, v.free + 5)); x = r.choice((0, 1, 2, c, c + 1, c - 1 if c else 0, LAST, LAST + 1, 0xFFFFFFF7, 0xFFFFFFF8, 0xFFFFFFFF, 0xFFFFFFF6, r.randrange(2, LAST), v.rootc, dcc)); struct.pack_into('<I', b, FAT + 4 * c, x); what.append(('fat', c, x))
        elif k < 0.78: q = BM + r.randrange((v.n + 7) // 8); b[q] = r.choice((0, 255, r.randrange(256))); what.append(('bitmap', q - BM))
        elif k < 0.9:
            s, n = r.choice(dirs); z = r.choice((32, 512, 4096)); q = s + r.randrange(max(1, n // z)) * z; b[q:q + z] = r.choice((bytes(z), r.randbytes(z), BASE[q + z:q + 2 * z], b'\xff' * z)); what.append(('block', q - s, z))
        else:
            fl = r.choice(('vol', 'fatoff', 'fatlen', 'heap', 'count', 'root', 'secsh', 'clsh', 'nfat', 'meta'))
            g = lambda *x: r.choice(x)
            if fl == 'vol': struct.pack_into('<Q', b, 72, g(0, 1, 8192, 2 ** 40, 2 ** 63, 2 ** 64 - 1))
            elif fl == 'fatoff': struct.pack_into('<I', b, 80, g(0, 1, 24, 127, 129, 8000, 2 ** 31, 2 ** 32 - 1))
            elif fl == 'fatlen': struct.pack_into('<I', b, 84, g(0, 1, 2, 8000, 2 ** 31, 2 ** 32 - 1))
            elif fl == 'heap': struct.pack_into('<I', b, 88, g(0, 1, 127, 128, 137, 8000, 2 ** 31, 2 ** 32 - 1))
            elif fl == 'count': struct.pack_into('<I', b, 92, g(0, 1, 2, 5, v.free, v.n - 1, v.n + 1, 100000))
            elif fl == 'root': struct.pack_into('<I', b, 96, g(0, 1, 2, 3, LAST, LAST + 1, 2 ** 32 - 1, dcc, subc, r.randrange(2, LAST)))
            elif fl == 'secsh': b[108] = g(0, 1, 8, 10, 12, 13, 31, 63, 64, 255)
            elif fl == 'clsh': b[109] = g(0, 1, 2, 4, 5, 10, 16, 17, 25, 31, 63, 64, 255)
            elif fl == 'nfat': b[110] = g(0, 1, 2, 255)
            else: q = v.at(v.rootc) + 32 * r.choice((1, 2)); struct.pack_into('<I' if r.random() < .5 else '<Q', b, q + r.choice((20, 24)), r.choice((0, 1, 2, LAST + 1, 2 ** 32 - 1, 100)))
            what.append(('boot', fl))
    return b, what
def run(exe, args, t=40):
    t0 = time.time()
    try: p = subprocess.run([exe] + args, capture_output=True, timeout=t, env={**os.environ, 'DYLD_INSERT_LIBRARIES': C + '/lib/libnosync.dylib'}); return p.returncode, p.stderr.decode('utf-8', 'replace')[-400:], time.time() - t0, p.stdout.decode('utf-8', 'replace')[-300:]
    except subprocess.TimeoutExpired: return 'HANG', '', time.time() - t0, ''
def one(i):
    r = random.Random(SEED * 1000003 + i); b, what = mutate(r); D = W + '/%05d' % i; os.makedirs(D + '/c'); img = D + '/i.img'; wr(img, b); out = []
    wr(D + '/c/copy.manifest.tsv', b'h\n'); wr(D + '/c/copy.result.json', b'{"code":0,"finished":true,"problems":0,"when":"x"}')
    for j, exe in enumerate(EXES):
        a = run(exe, ['check', img]); e = run(exe, ['extract', img, D + '/o%d' % j, '--log', D + '/l%d' % j, '--copied', D + '/c/copy.manifest.tsv']); out.append((a, e))
    ok = []
    for j in range(len(EXES)):
        bad = [p for p, d in truth.items() if not os.path.isfile(D + '/o%d/' % j + p) or rd(D + '/o%d/' % j + p) != d]; ok.append(len(bad))
    return i, what, out, ok
stat = {}; keep = []
with cf.ThreadPoolExecutor(3) as ex:
    for i, what, out, ok in ex.map(one, range(N)):
        for j, (a, e) in enumerate(out):
            for nm, x, bad in (('check', a, None), ('extract', e, ok[j])):
                key = (j, nm, x[0], 'lacking' if bad else ''); stat[key] = stat.get(key, 0) + 1
                if x[0] not in (0, 1, 2) or x[2] > 15: say('!!', i, 'exe', j, nm, x[0], '%.1fs' % x[2], what, x[1].strip().split('\n')[-1][:260])
            if e[0] == 0 and ok[j] and not any('resum' in w or w[0] == 'boot' for w in what): keep.append((j, i, what, ok[j], a[0]))
for k in sorted(stat, key=str): say(k, stat[k])
say('extract rc 0 although files are lacking or different, and nothing was re-checksummed:'); [say('  ', *k) for k in keep[:60]]; say(len(keep)); say(W)
