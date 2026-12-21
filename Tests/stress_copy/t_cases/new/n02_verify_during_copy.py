import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# C2: "verify" is started while the copy is still going on, and ends after it.  Is what it says true?
W = newdir('n02'); R = random.Random(2); src, dst, log = W + '/src', W + '/dst', W + '/log'
for i in range(40): put(src, 'Reel/clip%02d.mov' % i, R.randbytes(200_000 + i))
roots = dict(src=src, dst=dst, log=log)
# the copy needs 60 ms per file; verify reads the destination slowly (150 ms per read), as a big copy on a hard disk would
t0 = time.time(); c = start(copy_args(src, dst, log, verify=False), env_for('op=pread,root=src,err=0,delay=60', roots=roots))
while len([f for f in tree(dst) if f.endswith('.mov')] if os.path.isdir(dst) else []) < 12: time.sleep(0.01)
v = start(['verify', dst, '--log', log, '--progress-json'], env_for('op=pread,root=dst,err=0,delay=150', roots=roots)); tv = time.time()
done = {}
def wait_copy():
    done['r'] = finish(c, t0); done['t'] = time.time()
    time.sleep(0.2); flip(dst + '/Reel/clip35.mov', 1000)                  # what the disk wrote wrong in a file that was copied late
th = threading.Thread(target=wait_copy); th.start()
r = finish(v, tv); te = time.time(); th.join()
print('copy:', brief(done['r']), ' ended %.1f s after the verify was started' % (done['t'] - tv))
print('verify ended %.1f s after it was started: rc=%d %s' % (te - tv, r.rc, {k: r.last('verified').get(k) for k in VK + ('code', 'copyFinished')}))
print('files in the copy: %d; looked at by this verify: %d' % (len(tree(dst)), len(verified(log))))
print('differences to the source:', compare(src, dst))
