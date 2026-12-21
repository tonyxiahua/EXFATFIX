# one folder with 100 000 entries and 50 folders with 1000 each (empty files: they need no room): time, memory, lists of 1.2.2 and 1.2.1
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('h04', SCR)
def make(p, n, name):
    os.makedirs(p)
    for i in range(n): os.close(os.open(p + '/' + name % i, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
t0 = time.time()
make(d + '/src/einOrdner', 100000, 'Frame_%07d_Szene 12 Take 3.dpx')
for k in range(50): make(d + '/src/Tag_%03d/素材' % k, 1000, 'IMG_%05d_图片.JPG')
print('made in %.0f s' % (time.time() - t0), flush=True)
def timed(args, exe):
    p = subprocess.Popen(['/usr/bin/time', '-l', exe] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=PLAIN, cwd='/')
    r = finish(p, time.time(), 1500)
    e = r.err.split('\n')
    tm = [l.split() for l in e if ' real ' in l]; mem = [int(l.split()[0]) / 1e6 for l in e if 'maximum resident' in l or 'peak memory' in l]
    return r, tm[0] if tm else e[:3], mem
for nm, exe in (('1.2.2', EXE), ('1.2.1', OLD)):
    dst, log = d + '/dst' + nm, d + '/log' + nm
    for what, a in (('copy --verify', copy_args(d + '/src', dst, log)), ('verify alone', ['verify', dst, '--log', log]), ('copy --verify again', copy_args(d + '/src', dst, log))):
        r, tm, mem = timed(a, exe)
        print('%s %-20s %s  real/user/sys %s  max rss / footprint MB %s' % (nm, what, brief(r)[:170] if 'copy' in what else 'rc=%s %s' % (r.rc, r.out.strip().split('\n')[-1][:120]), ' '.join(tm), mem), flush=True)
    print('   lists: ' + ', '.join('%s %.1f MB' % (f, os.path.getsize(log + '/' + f) / 1e6) for f in sorted(os.listdir(log)) if os.path.isfile(log + '/' + f) and os.path.getsize(log + '/' + f) > 100000))
bad = compare(d + '/src', d + '/dst1.2.2'); print('compare with the copy of 1.2.2:', bad[:5])
print(d)
