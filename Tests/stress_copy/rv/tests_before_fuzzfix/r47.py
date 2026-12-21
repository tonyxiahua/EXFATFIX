import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
rnd = random.Random(147); out = threading.Lock()
def tell(*a):
    with out: say(*a)
def make(tag, n=80, size=20_000): W = place(tag); src = W + '/src'; [wr(src + '/%s/f%03d.dat' % ('ABCD'[i % 4], i), rnd.randbytes(size)) for i in range(n)]; return W, src, W + '/dst', W + '/log'
def gone(log): return [l[20:170] for l in logtext(log) if 'GONE' in l or 'another' in l or 'back' in l or 'FATAL' in l]
def src_size():
    W, src, dst, log = make('r47s'); p = start(['copy', src, dst, '--log', log, '--speed', 'full', '--progress-json'], ['pread|p=/src/|ms=40', 'statfs|p=/src|addblocks=1|t0=1.5']); t = time.time()
    while p.poll() is None and time.time() - t < 45: time.sleep(0.2)
    w = p.poll() is None; p.send_signal(signal.SIGTERM); p.communicate(); tell('R47 a) the size of the SOURCE volume changes by one block (UUID stays): still waiting after 45 s: %s, rc %d, files %d of 80 | %s' % (w, p.returncode, len(tree(dst)), gone(log)))
def dst_size():
    W, src, dst, log = make('r47d'); os.makedirs(dst + '/B'); os.chmod(dst + '/B', 0o555); r = copy(src, dst, log, ['pread|p=/src/|ms=20', 'statfs|p=/dst|addblocks=1|t0=0.5'], verify=False); tell('R47 b) the size of the DESTINATION changes, one folder is not writable:', brief(r), gone(log))
    W, src, dst, log = make('r47d2'); os.makedirs(dst + '/B'); os.chmod(dst + '/B', 0o555); r = copy(src, dst, log, verify=False); tell('       control, size constant:', brief(r), gone(log))
def no_uuid():
    W, src, dst, log = make('r47n', 20); nu = ['getattrlist|err=45']; r = copy(src, dst, log, nu); tell('R47 c) no UUID (a share): copy', brief(r)); v = go(['verify', dst, '--log', log, '--progress-json'], nu + ['statfs|p=/dst|addblocks=1']); tell('       verify, destination one block larger: rc', v.rc, {k: v.verified and v.verified.get(k) for k in ('ok', 'filesTotal', 'alreadyVerified')}, [x['message'] for x in v.ev if x.get('event') == 'log'])
    r = copy(src, dst, log, nu + ['statfs|p=/src|addblocks=1']); tell('       copy again, SOURCE share one block larger: rc', r.rc, r.err.strip()[-150:])
def renamed():
    W, src, dst, log = make('r50'); p = start(['copy', src, dst, '--log', log, '--speed', 'full', '--progress-json'], ['pread|p=/src/|ms=40']); time.sleep(1.5); os.rename(src, W + '/src_renamed'); t = time.time()
    while p.poll() is None and time.time() - t < 45: time.sleep(0.2)
    w = p.poll() is None; p.send_signal(signal.SIGTERM); p.communicate(); tell('R50 source folder renamed during the copy (its disk is there): still waiting after 45 s: %s, rc %d | %s' % (w, p.returncode, gone(log)))
def verify_gone():
    W, src, dst, log = make('r57', 200, 200_000); r = copy(src, dst, log, verify=False); P = W + '/pulled'
    R = ['pread|p=/dst/B/f021|err=5|max=1|mk=' + P, 'pread|p=/dst/|err=5|if=%s' % P] + ['%s|p=/dst|err=2|if=%s|frommk=1.5' % (c, P) for c in ('statfs', 'stat', 'lstat', 'open', 'opendir', 'getattrlist')]
    v = go(['verify', dst, '--log', log, '--progress-json'], R); x = [l.split('\t')[0] for l in lines(log + '/copy_verify.verified.tsv')[1:-1]]; tell('R57 disk with the copy pulled during verify: rc', v.rc, v.err.strip()[:80], {k: x.count(k) for k in set(x)}, 'events', [e.get('message', '')[:80] for e in v.ev if e.get('event') in ('error',)])
    v = verify(dst, log); tell('       verify again, disk is back: rc', v.rc, v.out.strip().split('\n')[-1]); 
    W, src, dst, log = make('r57b', 200, 200_000); r = copy(src, dst, log, verify=False); P = W + '/pulled'; R = [x.replace('r57_', 'r57b_') for x in []] + ['pread|p=/dst/B/f021|err=5|max=1|mk=' + P, 'pread|p=/dst/|err=5|if=%s' % P] + ['%s|p=/dst|err=2|if=%s|frommk=1.5' % (c, P) for c in ('statfs', 'stat', 'lstat', 'open', 'opendir', 'getattrlist')]
    v = go(['verify', dst, '--log', log, '--progress-json'], R); r = copy(src, dst, log); tell('       copy --verify afterwards instead: ', brief(r))
ts = [threading.Thread(target=f) for f in (src_size, dst_size, no_uuid, renamed, verify_gone)]
[t.start() for t in ts]; [t.join() for t in ts]
