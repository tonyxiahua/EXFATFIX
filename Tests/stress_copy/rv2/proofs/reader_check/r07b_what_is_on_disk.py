import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# how long does it take until small files and the lines of a list that only grows reach the image file?  (no copier here)
def sh(*a): return subprocess.run(a, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
def attach(f, at): r = sh('/usr/bin/hdiutil', 'attach', '-nobrowse', '-mountpoint', at, f); dev = [l.split()[0] for l in r.stdout.splitlines() if l.startswith('/dev/')]; return dev[0] if dev else (print(r.stdout, r.stderr), None)[1]
for FS in sys.argv[1:] or ['HFS+J', 'APFS']:
    W = newdir('r07b', SCR); mnt = W + '/mnt'; os.makedirs(mnt); img = W + '/i.dmg'; sh('/usr/bin/hdiutil', 'create', '-size', '60m', '-fs', FS, '-volname', 'rv2readertest', '-type', 'UDIF', img); dev = attach(img, mnt); print(FS, dev); t0 = time.time(); clones = []
    L = open(mnt + '/list', 'ab', buffering=0); R = random.Random(1)
    for i in range(700):
        with open(mnt + '/f%03d.tmp' % i, 'wb') as f: f.write(R.randbytes(20_000))
        os.rename(mnt + '/f%03d.tmp' % i, mnt + '/f%03d' % i); L.write(b'%03d %s\n' % (i, b'x' * 150)); time.sleep(0.1)
        if i % 50 == 49: f = W + '/c%d.dmg' % i; sh('/bin/cp', '-c', img, f); clones.append((i + 1, time.time() - t0, f))
    L.close(); sh('/usr/bin/hdiutil', 'detach', dev)
    for n, t, f in clones:
        dev = attach(f, mnt)
        if not dev: continue
        fs = [x for x in os.listdir(mnt) if x.startswith('f') and '.' not in x]; lst = get(mnt + '/list').split(b'\n')[:-1] if os.path.exists(mnt + '/list') else []; R = random.Random(1); data = [R.randbytes(20_000) for _ in range(n)]
        ok = [int(l[:3]) for l in lst if len(l) == 154 and l[:3].isdigit()]; badfile = [i for i in ok if not os.path.exists(mnt + '/f%03d' % i) or get(mnt + '/f%03d' % i) != data[i]]
        print('  %5.1f s, written %d files: on the disk %d files, %d lines (%d readable); lines whose file is not right on the disk: %d %s' % (t, n, len(fs), len(lst), len(ok), len(badfile), badfile[:5])); sh('/usr/bin/hdiutil', 'detach', dev)
