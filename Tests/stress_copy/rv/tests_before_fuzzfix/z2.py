import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
rnd = random.Random(6); W = place('z2', True)
def build(p, **k):
    v = Vol(p, **k); T = {}
    def f(d, n, size, **q): x = rnd.randbytes(size); T[d + n] = x; return v.file(n, x, **q)
    inner = b''.join(f('DCIM/', 'C%03d.MOV' % i, 70000 + i, chain=i % 2 == 0) for i in range(40)); v.root(v.folder('DCIM', inner), f('', 'a.mov', 300000)); return v, T
def readout(img, T, name):
    j = W + '/' + name + '.json'; c = go(['check', img, '--json', j]); D = W + '/o_' + name; L = W + '/l_' + name; os.makedirs(L + 'c'); wr(L + 'c/copy.manifest.tsv', b'h\n'); wr(L + 'c/copy.result.json', b'{"code":0,"finished":true,"problems":0,"when":"x"}')
    e = go(['extract', img, D, '--log', L, '--copied', L + 'c/copy.manifest.tsv'])
    right = sum(os.path.exists(D + '/' + p) and rd(D + '/' + p) == x for p, x in T.items())
    say('  ', name, '| check rc', c.rc, (c.out.split('\n')[0] + ' ' + c.err.strip()[-120:])[:200], '| extract rc', e.rc, e.out.strip().split('\n')[-1][:120], e.err.strip()[-150:], '| right', right, 'of', len(T)); return c, e
say('== truncated image (a rescue image that was not finished)')
v, T = build(W + '/full.img', size=32 << 20, cs=32768); v.done(); full = rd(W + '/full.img'); used = v.at(v.free)
readout(W + '/full.img', T, 'full')
for cut, nm in ((used - 400000, 'last files lacking'), (v.at(v.rootc + 20), 'most files lacking'), (used, 'only free space lacking'), (v.at(v.bmc) + 100, 'ends in the bitmap'), (70000, 'ends in the FAT')):
    p = W + '/cut_%s.img' % nm.replace(' ', '_'); wr(p, full[:cut]); readout(p, T, 'cut_' + nm.replace(' ', '_'))
say('== 4096-byte sectors')
v, T = build(W + '/s4k.img', size=32 << 20, cs=32768); v.done(); b = bytearray(rd(W + '/s4k.img'))
# rewrite the boot sector with 4096-byte sectors: FAT and heap have to start at multiples of 4096
old_fat, old_heap = v.fatsec * 512, v.heapsec * 512; say('   fat at', old_fat, old_fat % 4096, 'heap', old_heap, old_heap % 4096)
struct.pack_into('<QQIIIIIIHHBBBBB', b, 64, 0, len(b) // 4096, old_fat // 4096, -(-v.fatlen // 8), old_heap // 4096, v.n, v.rootc, 0xCAFE1234, 0x100, 0, 12, (v.cs // 4096).bit_length() - 1, 1, 0x80, 50)
wr(W + '/s4k.img', bytes(b)); readout(W + '/s4k.img', T, 's4k')
