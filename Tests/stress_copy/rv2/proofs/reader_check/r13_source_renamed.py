import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# The person gives the source disk another name in Finder while it is being copied: macOS then moves its place from /Volumes/OLD to /Volumes/NEW (it renames the folder on which
# the disk is mounted, and that is what is done here with the mount point of a small HFS+ image in the scratch folder).  All files stay readable all the time.
def sh(*a): return subprocess.run(a, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
W = newdir('r13', SCR); old, new = W + '/OLD', W + '/NEW'; os.makedirs(old); img = W + '/src.dmg'; R = random.Random(13)
r = sh('/usr/bin/hdiutil', 'create', '-size', '8m', '-fs', 'HFS+J', '-volname', 'rv2readersrc', '-type', 'UDIF', img)
def attach(at): r = sh('/usr/bin/hdiutil', 'attach', '-nobrowse', '-owners', 'on', '-mountpoint', at, img); dev = [l.split()[0] for l in r.stdout.splitlines() if l.startswith('/dev/')]; return dev[0] if dev else print(r.stdout, r.stderr)
def mounted(): return [l.split(' (')[0].replace(W, 'W') for l in sh('/sbin/mount').stdout.splitlines() if W in l]
dev = attach(old)
for i in range(40): put(W, 'OLD/Reel/clip%02d.mov' % i, R.randbytes(20_000))
dst, log = W + '/dst', W + '/log'; roots = dict(src=old, dst=dst, log=log); T0 = time.time()
try:
    p = start(copy_args(old, dst, log), env_for('op=open,path=/Reel/clip,npath=/dst/,err=0,delay=150', None, roots)); ev = []
    def rd():
        for l in p.stdout: ev.append((time.time() - T0, json.loads(l)))
    t = threading.Thread(target=rd); t.start(); say = lambda a: print('%5.1f s  %s' % (time.time() - T0, a), flush=True)
    time.sleep(3); say('in the copy: %d of 40; mounted: %s' % (len(tree(dst)), mounted())); os.rename(old, new); say('the disk has another name now; mounted: %s; its files can be read: %s' % (mounted(), len(os.listdir(new + '/Reel')) == 40))
    time.sleep(25); say('in the copy: %d of 40, waiting: %s' % (len(tree(dst)), [e for _, e in ev if e.get('event') == 'progress'][-1].get('waiting')))
    for a, e in ev:
        if e.get('event') == 'log' and ('GONE' in e['message'] or 'back' in e['message']): print('        %5.1f s  log: %s' % (a, e['message'].replace(W, 'W')))
    say('"eject it and plug it in again": ' + sh('/usr/bin/hdiutil', 'detach', dev).stdout.strip()); time.sleep(2); dev = attach(new); say('it comes back with its name; mounted: %s' % mounted())
    time.sleep(25); say('in the copy: %d of 40, waiting: %s, still running: %s' % (len(tree(dst)), [e for _, e in ev if e.get('event') == 'progress'][-1].get('waiting'), p.poll() is None))
    say('the old name again (or: stop, and start the copy anew)'); sh('/usr/bin/hdiutil', 'detach', dev); os.makedirs(old, exist_ok=True); dev = attach(old); p.wait(60); t.join(); say('exit code %s, in the copy: %d of 40' % (p.returncode, len(tree(dst))))
finally:
    if p.poll() is None: p.send_signal(15)
    if dev: print(sh('/usr/bin/hdiutil', 'detach', dev).stdout.strip())
    print('still mounted:', mounted())
