import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# M4, my own: the disk was given another name during the copy, the person presses stop and starts again.  (1) the command line with the same
# two folders, (2) the place that the app would choose for the disk under its new name (JobPlace, through a hidden command in my build).
def sh(*a): return subprocess.run(a, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
PROBE = SCR + '/build/debug/exfat-doctor'
W = newdir('x3', SCR); old, new = W + '/OLD', W + '/NEW'; os.makedirs(old); img = W + '/src.dmg'; R = random.Random(13)
sh('/usr/bin/hdiutil', 'create', '-size', '8m', '-fs', 'HFS+J', '-volname', 'rv2rcsrc', '-type', 'UDIF', img)
def attach(at): r = sh('/usr/bin/hdiutil', 'attach', '-nobrowse', '-owners', 'on', '-mountpoint', at, img); dev = [l.split()[0] for l in r.stdout.splitlines() if l.startswith('/dev/')]; return dev[0] if dev else print(r.stdout, r.stderr)
def mounted(): return [l.split(' (')[0].replace(W, 'W') for l in sh('/sbin/mount').stdout.splitlines() if W in l]
dev = attach(old)
for i in range(20): put(W, 'OLD/Reel/clip%02d.mov' % i, R.randbytes(20_000))
out = W + '/backup'; dst, log = out + '/OLD', out + '/OLD_拷贝记录'; os.makedirs(out)                      # as the app names them
try:
    p = start(copy_args(old, dst, log), env_for('op=open,path=/Reel/clip,npath=/backup/,err=0,delay=150', None, dict(src=old, dst=dst, log=log)))
    time.sleep(2); print('in the copy: %d of 20' % len(tree(dst))); print('before the new name:', sh(PROBE, 'rc-place', out, old).stdout.strip())
    os.rename(old, new); time.sleep(2); p.send_signal(signal.SIGTERM); p.wait(30); print('renamed, stopped: rc=%s, in the copy: %d of 20; mounted: %s' % (p.returncode, len(tree(dst)), mounted()))
    print('after the new name, the app  :', sh(PROBE, 'rc-place', out, new).stdout.strip())
    r = run(copy_args(new, dst, log)); print('command line, same two folders:', brief(r))
    os.rename(new, old); print('the old name given back, the app:', sh(PROBE, 'rc-place', out, old).stdout.strip())
finally:
    if p.poll() is None: p.send_signal(15)
    if dev: print(sh('/usr/bin/hdiutil', 'detach', dev).stdout.strip())
    print('still mounted:', mounted())
