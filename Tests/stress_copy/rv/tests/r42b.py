import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
rnd = random.Random(1422); HEAD = 'status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\tdst_mtime\tbad_bytes\n'
# a. extract a file whose entry says 2^63 bytes
W = place('r42b', True)
for L in (2 ** 63, 2 ** 63 - 1, 10 ** 18):
    v = Vol('%s/x%d.img' % (W, L % 97)); v.root(v.file('a_good.mov', b'g' * 50_000), ent('bad.mov', cluster=v.take(1), size=L), v.file('z_good.mov', b'z' * 50_000)); p = v.done()
    os.makedirs(p + '_c'); open(p + '_c/copy.manifest.tsv', 'w').write(HEAD); json.dump(dict(finished=True, code=0, problems=0, when=''), open(p + '_c/copy.result.json', 'w'))
    e = go(['extract', p, p + '_o', '--log', p + '_l', '--copied', p + '_c/copy.manifest.tsv']); say('extract --copied with an entry of', L, 'bytes: rc', e.rc, tree(p + '_o')[:5] if os.path.exists(p + '_o') else None, problems(p + '_l', 'extract'))
# b. manifest with impossible dates
W = place('r42c'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/a.mov', b'a' * 1000); wr(src + '/b.mov', b'b' * 1000); r = copy(src, dst, log); say('copy', r.rc)
m = rd(log + '/copy.manifest.tsv').decode()
def with_lines(x): open(log + '/copy.manifest.tsv', 'w').write(m + x)
for name, x in (('mtime = Int64.min', 'OK\t1000\t-9223372036854775808\t0\t1\t-\ta.mov\ta.mov\t0.000\t0\n'), ('mtime = Int64.min + 1', 'OK\t1000\t-9223372036854775807\t0\t1\t-\ta.mov\ta.mov\t0.000\t0\n'), ('mtime = Int64.max', 'OK\t1000\t9223372036854775807\t-5\t1\t-\ta.mov\ta.mov\t0.000\t0\n'), ('size = -5', 'OK\t-5\t1700000000\t1700000000\t1\t-\ta.mov\ta.mov\t0.000\t0\n'), ('mtime ok, birthtime = Int64.min', 'OK\t1000\t1700000900\t-9223372036854775808\t1\t-\ta.mov\ta.mov\t0.000\t0\n')):
    with_lines(x); r = copy(src, dst, log, verify=False); say('copy with a line:', name, '-> rc', r.rc, (r.err.strip()[:100]))
with_lines(''.join('OK\t9223372036854775807\t1700000000\t1700000000\t1\t-\tq%d\tq%d\t0.000\t0\n' % (i, i) for i in range(3))); r = verify(dst, log); say('verify with 3 lines of Int64.max bytes: rc', r.rc, r.out.strip()[:100], r.err.strip()[:100])
with_lines('')
# c. piece record of a large file with a piece number beyond the end
W = place('r42d'); src, dst, log = W + '/src', W + '/dst', W + '/log'; g = wr(src + '/big.mov', rnd.randbytes(64 << 20))
p = start(['copy', src, dst, '--log', log, '--speed', 'full'], ['pread|p=/src/big.mov|a=%d|b=%d|ms=1500' % (32 << 20, 64 << 20)]); time.sleep(4); p.send_signal(signal.SIGTERM); p.communicate(); rec = log + '/copy.partial/' + os.listdir(log + '/copy.partial')[0]; base = rd(rec); say('stopped rc', p.returncode, 'record lines', base.count(b'\n') - 1)
keep = rd(dst + '/big.mov.exfatdoctor_partial')
for no in (8, 999999, 2 ** 40, 2 ** 63 - 1):
    open(rec, 'wb').write(base + b'%d\t%s\n' % (no, b'a' * 64)); open(dst + '/big.mov.exfatdoctor_partial', 'wb').write(keep)
    for k in (1, 2):
        r = copy(src, dst, log, verify=False); say('piece number', no, 'run', k, ': rc', r.rc, 'copied right:', os.path.exists(dst + '/big.mov') and rd(dst + '/big.mov') == g, r.err.strip()[:80])
        if r.rc == 0: break
    if r.rc == 0: shutil.move(dst + '/big.mov', W + '/done_%d' % no); shutil.move(log + '/copy.manifest.tsv', W + '/man_%d' % no); os.makedirs(log + '/copy.partial', exist_ok=True)
# d. stat sizes
W = place('r42e'); src, dst, log = W + '/src', W + '/dst', W + '/log'; [wr(src + '/s%d.mov' % i, b's' * 1000) for i in range(4)]
r = copy(src, dst, log, ['lstat|p=/src/s1.mov|size=-1', 'fstat|p=/src/s1.mov|size=-1']); say('st_size -1: rc', r.rc, tree(dst)); 
r = copy(src, dst + '2', log + '2', sum([['lstat|p=/src/s%d.mov|size=9223372036854775807' % i, 'fstat|p=/src/s%d.mov|size=9223372036854775807' % i] for i in range(3)], []), verify=False); say('three files of 2^63-1 bytes: rc', r.rc, r.err.strip()[:100], tree(dst + '2'))
r = copy(src, dst + '3', log + '3', sum([['lstat|p=/src/s%d.mov|size=9223372036854775807' % i, 'fstat|p=/src/s%d.mov|size=9223372036854775807' % i] for i in range(1)], []), verify=False); say('one file of 2^63-1 bytes: rc', r.rc, r.err.strip()[:100], tree(dst + '3'), problems(log + '3'))
say(W)
