import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
rnd = random.Random(163)
def r62():
    W = place('r62x'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/big.mov', rnd.randbytes(64 << 20)); t = time.time()
    r = copy(src, dst, log, ['pwrite|p=/dst/big.mov|a=%d|b=%d|ms=1500|err=28' % (8 << 20, 16 << 20), 'pread|p=/src/big.mov|a=%d|b=%d|max=1|ms=160000' % (24 << 20, (24 << 20) + 1)], verify=False); say('R62 destination full while a read of the source hangs: rc %d after %.0f s | %s | a word about the full disk: %s' % (r.rc, time.time() - t, [l[20:] for l in logtext(log) if 'FATAL' in l], any('ENOSPC' in l or '写满' in l for l in logtext(log) + errors(log) + problems(log))))
def r63():
    W = place('r63', True); v = Vol(W + '/a.img', size=512 << 20, cs=4096, rootclusters=40); v.root(*[v.folder('d%04d' % i, ent('x.txt')) for i in range(1500)]); v.done()
    for cmd in (['extract', W + '/a.img', W + '/out', '--log', W + '/log'], ['check', W + '/a.img']):
        t0 = time.time(); p = start(cmd, ['pread|p=/a.img|ms=20']); time.sleep(4); p.send_signal(signal.SIGTERM); t = time.time(); p.communicate(); say('R63 %s while it reads 1500 folders (20 ms each): ended %.0f s after Stop, rc %d' % (cmd[0], time.time() - t, p.returncode))
    # with the stop file, as the app does it
    q = start(['extract', W + '/a.img', W + '/out3', '--log', W + '/log3', '--stop-file', W + '/stop'], ['pread|p=/a.img|ms=20']); time.sleep(4); open(W + '/stop', 'w').close(); t = time.time(); q.communicate(); say('    extract, stop file: ended %.0f s after it appeared, rc %d' % (time.time() - t, q.returncode))
ts = [threading.Thread(target=f) for f in (r62, r63)]; [t.start() for t in ts]; [t.join() for t in ts]
