import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
W = place('r42', True); rnd = random.Random(142); N = [0]
def img(f, **k): N[0] += 1; v = Vol('%s/%d.img' % (W, N[0]), **k); v.root(v.file('good.mov', rnd.randbytes(50_000))); f(v); p = v.done(); return p
def poke(p, off, b):
    with open(p, 'r+b') as f: f.seek(off); f.write(b)
def both(tag, p):
    r = go(['check', p, '--json', p + '.json']); e = go(['extract', p, p + '_out', '--log', p + '_log', '--path', 'good.mov']); e2 = go(['extract', p, p + '_out2', '--log', p + '_log2'])
    say('%-58s check rc %4d %s | extract --path good.mov rc %4d, read out: %s | extract rc %d' % (tag, r.rc, (r.out.split('\n')[0] + ' ' + r.err.strip().split('\r')[-1][-70:]).strip()[:90], e.rc, os.path.exists(p + '_out/good.mov'), e2.rc))
for name, size, cl in (('2^64-1', 2 ** 64 - 1, 9), ('2^64-40000', 2 ** 64 - 40000, 9), ('2^63', 2 ** 63, 9), ('2^62', 2 ** 62, 9), ('1 EB', 10 ** 18, 9), ('100 TB', 10 ** 14, 9)):
    for chain in (False, True): both('file entry: length %s, %s' % (name, 'FAT chain' if chain else 'contiguous'), img(lambda v: v.root(ent('bad.mov', cluster=v.take(1), size=size, chain=chain))))
both('folder entry: length 2^64-1, contiguous', img(lambda v: v.root(ent('badfolder', cluster=v.take(1), size=2 ** 64 - 1, folder=True))))
both('folder entry: length 2^40, contiguous', img(lambda v: v.root(ent('badfolder', cluster=v.take(1), size=2 ** 40, folder=True))))
p = img(lambda v: None); poke(p, 92, struct.pack('<I', 0xFFFFFFFF)); both('boot: ClusterCount 0xFFFFFFFF', p)
p = img(lambda v: None); poke(p, 92, struct.pack('<I', 0xFFFFFFF0)); both('boot: ClusterCount 0xFFFFFFF0', p)
for k, o, name in ((1, 24, 'bitmap'), (2, 24, 'up-case')):
    for L in (2 ** 63, 2 ** 64 - 1, 2 ** 40):
        v = Vol('%s/m%d_%d.img' % (W, k, N[0])); N[0] += 1; v.root(v.file('good.mov', b'g' * 50_000)); rc = v.at(v.rootc); p = v.done(); poke(p, rc + 32 * k + o, struct.pack('<Q', L)); both('%s length %d' % (name, L), p)
say(W)
