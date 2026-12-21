import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
rnd = random.Random(9)
def res(log):
    try: return rd(log + '/copy.result.json')[:120]
    except OSError as e: return str(e)
for fs in ('HFS+', 'APFS'):
    W = place('z5' + fs.replace('+', ''), True); img = W + '/s.dmg'; mp = W + '/m'; os.makedirs(mp)
    subprocess.run(['/usr/bin/hdiutil', 'create', '-size', '24m', '-fs', fs, '-volname', 'Z5SMALL', img], check=True, capture_output=True)
    out = subprocess.run(['/usr/bin/hdiutil', 'attach', img, '-nobrowse', '-mountpoint', mp], check=True, capture_output=True, text=True).stdout; dev = out.split()[0]
    try:
        src, dst, log = W + '/src', W + '/dst', mp + '/log'
        for i in range(5): wr(src + '/a%d.mov' % i, rnd.randbytes(2000))
        r = copy(src, dst, log); say(fs, 'run 1', brief(r), res(log))
        for i in range(300): wr(src + '/b%03d.mov' % i, rnd.randbytes(2000))
        with open(mp + '/filler', 'wb', 0) as f:                 # fill the disk with the log folder to the last byte
            for z in (1 << 20, 65536, 4096, 512, 1):
                try:
                    while True: f.write(b'\1' * z)
                except OSError: pass
        r = copy(src, dst, log); say(fs, 'run 2, log disk full', brief(r)[:260], '| files in the copy', len(tree(dst)), 'of 305 | result.json', res(log))
        v = verify(dst, log); say(fs, 'verify rc', v.rc, (v.out + v.err).strip().replace('\n', ' | ')[:200])
    finally: say(subprocess.run(['/usr/bin/hdiutil', 'detach', dev], capture_output=True, text=True).stdout.strip())
