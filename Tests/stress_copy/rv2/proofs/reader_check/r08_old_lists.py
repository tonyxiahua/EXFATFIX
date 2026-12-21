exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs/reader_check/c.py').read())
# a copy made by version 1.2.1 goes on with 1.2.2: strange names, many files
OLD = '/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/review2/exfat-doctor-121'
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
W = newdir('r08', SCR); R = random.Random(8); src, dst, log = W + '/src', W + '/dst', W + '/log'
names = ['plain.mov', 'back\\slash.mov', 'ends with\\', 'a\\tb.mov', 'a\\nb.mov', 'real\ttab.mov', 'new\nline.mov', 'cr\rname.mov', 'a\\x41b.mov', '\\\\double.mov', 'Ünï.mov', 'combining é.mov', '素材 1.mov', 'colon:name.mov', 'trail .mov ', '.hidden', '._x.mov', 'x.mov', 'emoji 😀.mov']
for n in names: put(src, 'D/' + n, R.randbytes(200 + len(n)))
os.symlink('x.mov', src + '/D/link'); os.makedirs(src + '/D/empty\\folder'); os.makedirs(src + '/D/tab\tfolder/in'); put(src, 'D/tab\tfolder/f', b'f')
def short(r): return brief(r)
r = run(copy_args(src, dst, log), exe=OLD); print('1.2.1:', short(r), '| differences:', compare(src, dst)); print('   manifest columns:', sorted({len(m) for m in manifest(log)}), len(manifest(log)))
before = {f: os.lstat(dst + '/' + f).st_ino for f in tree(dst)}
r = run(copy_args(src, dst, log)); print('1.2.2 goes on:', short(r), P(log), '| differences:', compare(src, dst)); after = {f: os.lstat(dst + '/' + f).st_ino for f in tree(dst)}
print('   copied again:', [f for f in after if after[f] != before.get(f)], '| new names in the copy:', [f for f in after if f not in before])
r = run(copy_args(src, dst, log)); print('1.2.2 again:', short(r), P(log))
