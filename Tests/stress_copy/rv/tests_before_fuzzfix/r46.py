import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
# R46: the source drops out (reads fail at once, the mount point answers 1.5 s longer, all is back after 8 s); with and without a bad spot a few seconds earlier
def scene(tag, bad, scope='/src', back=8.0, stays=False, folders=200):
    W = place('r46_' + tag); src, dst, log = W + '/src', W + '/dst', W + '/log'; rnd = random.Random(146); g = {}
    for d in range(folders):
        for k in range(4): n = 'F%03d/f%d.dat' % (d, k); g[n] = wr(src + '/' + n, rnd.randbytes(6000))
    P = W + '/pulled'; w = '|if=%s|tomk=%g' % (P, back); u = '|if=%s|frommk=1.5|tomk=%g' % (P, back); R = []
    if bad: R.append('pread|p=/src/F050/f2.dat|a=4096|b=6000|err=5')
    R.append('readdir|p=/src/F051|err=5|max=1|mk=' + P); R += ['%s|p=%s|err=5%s' % (c, scope, w) for c in ('pread', 'readdir')]
    if not stays: R += ['%s|p=/src|err=2%s' % (c, u) for c in ('statfs', 'lstat', 'stat', 'opendir', 'open', 'getattrlist')]
    r = copy(src, dst, log, R, verify=False); t = os.stat(P).st_mtime if os.path.exists(P) else 0; right = sum(os.path.exists(dst + '/' + n) and rd(dst + '/' + n) == d for n, d in g.items())
    say('%-34s %s | ended %.1f s after the drop-out | right in the copy %d of %d' % (tag, brief(r), time.time() - t, right, len(g))); say('      ', [l[20:150] for l in logtext(log) if not any(x in l for x in ('START', 'speed', 'WARN', 'FINISHED', 'FAILED {'))][:5]); say('       problems', len(problems(log)), [p for p in problems(log) if 'same_disk' not in p][:3])
    r = copy(src, dst, log, verify=True); say('       a run afterwards:', brief(r))
if __name__ == '__main__':
    ts = [threading.Thread(target=scene, args=a, kwargs=k) for a, k in ((('A_no_trouble_before', False), {}), (('B_bad_spot_before', True), {}), (('C_bad_spot_top_folder_cached', True, '/src/F'), {}), (('D_bus_reset_6s_disk_stays', False, '/src/F', 6.0, True), {}))]
    [t.start() for t in ts]; [t.join() for t in ts]
