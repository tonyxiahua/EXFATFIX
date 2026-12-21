import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
rnd = random.Random(145); out = threading.Lock()
def tell(*a):
    with out: say(*a)
def hang(tag, name, size, ms, stop_at=3.0):
    W = place('r45_' + tag); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/' + name, rnd.randbytes(size)); p = start(['copy', src, dst, '--log', log, '--speed', 'full', '--progress-json'], ['pread|p=/src/%s|a=0|b=1|max=1|ms=%d' % (name, ms)])
    time.sleep(stop_at); p.send_signal(signal.SIGTERM); t = time.time(); p.communicate(); tell('R45 %s (%d MB): a read hangs %d s; ended %.0f s after Stop, rc %d | %s' % (tag, size >> 20, ms // 1000, time.time() - t, p.returncode, [l[20:140] for l in logtext(log) if 'FATAL' in l or '2 分钟' in l]))
def hang_verify():
    W = place('r45v'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/a.mov', rnd.randbytes(1 << 20)); copy(src, dst, log, verify=False); p = start(['verify', dst, '--log', log], ['pread|p=/dst/a.mov|max=1|ms=40000']); time.sleep(2); p.send_signal(signal.SIGTERM); t = time.time(); p.communicate(); tell('   verify: a read of the copy hangs 40 s; ended %.0f s after Stop, rc %d' % (time.time() - t, p.returncode))
def r62():
    W = place('r62'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/big.mov', rnd.randbytes(64 << 20)); t = time.time()
    r = copy(src, dst, log, ['pwrite|p=/dst/big.mov|a=%d|b=%d|err=28' % (8 << 20, 16 << 20), 'pread|p=/src/big.mov|a=%d|b=%d|max=1|ms=160000' % (24 << 20, (24 << 20) + 1)], verify=False); tell('R62 destination full while a read of the source hangs: rc %d after %.0f s | %s | a word about the full disk: %s' % (r.rc, time.time() - t, [l[20:] for l in logtext(log) if 'FATAL' in l], any('ENOSPC' in l or '写满' in l for l in logtext(log) + errors(log) + problems(log))))
def r62b():
    W = place('r62b'); src, dst, log = W + '/src', W + '/dst', W + '/log'; wr(src + '/big.mov', rnd.randbytes(64 << 20)); r = copy(src, dst, log, ['pwrite|p=/dst/big.mov|a=%d|b=%d|err=28' % (8 << 20, 16 << 20)], verify=False); tell('R62 control, source does not hang: rc %d %s' % (r.rc, [l[20:] for l in logtext(log) if 'FATAL' in l]))
def r63():
    W = place('r63', True); v = Vol(W + '/a.img', size=512 << 20, cs=4096); v.root(*[v.folder('d%04d' % i, ent('x.txt')) for i in range(1500)]); v.done()
    for cmd in (['extract', W + '/a.img', W + '/out', '--log', W + '/log'], ['check', W + '/a.img']):
        p = start(cmd, ['pread|p=/a.img|ms=20']); time.sleep(4); p.send_signal(signal.SIGTERM); t = time.time(); p.communicate(); tell('R63 %s while it reads 1500 folders (20 ms each): ended %.0f s after Stop, rc %d' % (cmd[0], time.time() - t, p.returncode))
ts = [threading.Thread(target=f, args=a) for f, a in ((hang, ('small', 'small.mov', 1 << 20, 60000)), (hang, ('large', 'big.mov', 64 << 20, 60000)), (hang, ('large_long', 'big.mov', 64 << 20, 200000)), (hang_verify, ()), (r62, ()), (r62b, ()), (r63, ()))]
[t.start() for t in ts]; [t.join() for t in ts]
