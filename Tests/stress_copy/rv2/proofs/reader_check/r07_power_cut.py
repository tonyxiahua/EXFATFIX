import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# What a power cut (or the destination disk being pulled out) leaves.  The destination is an HFS+/APFS disk image in the scratch folder; the image file is cloned
# in the middle of the copy: that is what the disk holds at that moment, without what macOS still has in memory.  Then the clone is mounted and the same copy is started again.
FS = sys.argv[1] if len(sys.argv) > 1 else 'HFS+J'; N = int(sys.argv[2]) if len(sys.argv) > 2 else 1500; CUTS = [float(x) for x in sys.argv[3].split(',')] if len(sys.argv) > 3 else [10, 20, 29, 31, 33, 36, 40]
def sh(*a): return subprocess.run(a, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
W = newdir('r07', SCR); src = W + '/src'; R = random.Random(7); mnt = W + '/mnt'; os.makedirs(mnt)
for i in range(N): put(src, 'Day %d/still%04d.jpg' % (i // 300, i), R.randbytes(30_000))
img = W + '/dest.dmg'; r = sh('/usr/bin/hdiutil', 'create', '-size', '120m', '-fs', FS, '-volname', 'rv2readertest', '-type', 'UDIF', img); print(r.stdout.strip(), r.stderr.strip())
def attach(f, at): r = sh('/usr/bin/hdiutil', 'attach', '-nobrowse', '-owners', 'on', '-mountpoint', at, f); dev = [l.split()[0] for l in r.stdout.splitlines() if l.startswith('/dev/')]; return dev[0] if dev else (print(r.stdout, r.stderr), None)[1]
def detach(dev): print('   detach', dev, sh('/usr/bin/hdiutil', 'detach', dev).stdout.strip())
dev = attach(img, mnt); dst, log = mnt + '/copy', mnt + '/copy_log'; roots = dict(src=src, dst=dst, log=log); t0 = time.time()
p = start(copy_args(src, dst, log, verify=False), env_for('op=open,root=src,err=0,delay=25', None, roots, extra={'FX_REALSYNC': '1'})); clones = []
for c in CUTS:
    time.sleep(max(0, t0 + c - time.time()))
    if p.poll() is not None: break
    f = W + '/cut_%g.dmg' % c; sh('/bin/cp', '-c', img, f); clones.append((c, f, len([1 for _, _, fs in os.walk(dst) for x in fs])))
p.send_signal(15); r = finish(p, t0); print('the copy itself:', brief(r), '%.0f s' % r.secs); detach(dev)
for c, f, there in clones:
    dev = attach(f, mnt)
    if not dev: continue
    rows = [m for m in manifest(log) if m[0] == 'OK']; bad = []
    for m in rows:
        q = dst + '/' + m[7]
        if not os.path.exists(q): bad.append('missing')
        elif os.path.getsize(q) != int(m[1]): bad.append('size %d' % os.path.getsize(q))
        elif sha(q) != m[5]: bad.append('CONTENT, %s' % ('all zero' if not any(get(q)) else 'other bytes'))
    print('--- power cut after %g s: %d files were in the copy then; on the disk: %d lines OK in the list, of these %d are not right: %s' % (c, there, len(rows), len(bad), {b: bad.count(b) for b in sorted(set(bad))}), flush=True)
    r = run(copy_args(src, dst, log, verify=False)); wrong = [x for x in compare(src, dst) if 'DATE' not in x[0]]
    print('    the same copy again, without --verify:', brief(r)); print('    files that are wrong in the copy now: %d' % len(wrong), wrong[:3], '| problems.tsv:', [x for x in problems(log) if x[0] != 'same_disk'][:3], flush=True)
    if wrong: r = run(['verify', dst, '--log', log]); print('    verify:', r.rc, r.out.strip().split('\n')[-1][:200])
    detach(dev)
