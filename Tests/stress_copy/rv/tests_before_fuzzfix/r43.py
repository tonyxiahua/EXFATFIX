import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
W = place('r43', True); rnd = random.Random(143); v = Vol(W + '/d.img'); v.root(*[v.file('f%02d.mov' % i, rnd.randbytes(50_000)) for i in range(20)]); p = v.done()
M = W + '/full'; os.makedirs(M); subprocess.run(['hdiutil', 'create', '-quiet', '-size', '3m', '-fs', 'HFS+', '-volname', 'RC43', W + '/s.dmg'], check=True)
dev = subprocess.run(['hdiutil', 'attach', '-nobrowse', '-mountpoint', M, W + '/s.dmg'], capture_output=True, text=True, check=True).stdout.split()[0]
try:
    for n in ('prog1', 'prog2'): open(M + '/' + n, 'w').close()
    f = open(M + '/filler', 'wb', buffering=0); n = 0
    try:
        while True: n += f.write(bytes(4096))
    except OSError as e: say('disk filled:', n, 'bytes,', e.strerror)
    r = go(['check', p, '--json', W + '/j1.json', '--progress', M + '/prog1']); say('check, progress file on the full disk: rc', r.rc, '| report written:', os.path.exists(W + '/j1.json'), '|', r.err.strip().split('\n')[0][:200])
    r = go(['extract', p, W + '/out', '--log', W + '/log', '--path', 'f00.mov', '--path', 'f07.mov', '--progress', M + '/prog2']); say('extract: rc', r.rc, '| files read out:', tree(W + '/out') if os.path.exists(W + '/out') else None, '|', r.err.strip().split('\n')[0][:200])
finally: f.close(); say(subprocess.run(['hdiutil', 'detach', dev], capture_output=True, text=True).stdout.strip())
# closed stderr / stdout
for redir in ('2>&-', '>&-', '2>&- >&-'):
    q = subprocess.run(['/bin/sh', '-c', '"%s" check "%s" --json "%s/j2.json" %s' % (EXE, p, W, redir)], capture_output=True, text=True); say('check with', redir, ': rc', q.returncode)
q = subprocess.run(['/bin/sh', '-c', '"%s" copy "%s" "%s/dstx" --log "%s/logx" --speed full 2>&-' % (EXE, C + '/lib', W, W)], capture_output=True, text=True); say('copy with 2>&- : rc', q.returncode)
# progress file that cannot be written (belongs to nobody / read-only)
open(W + '/ro', 'w').close(); os.chmod(W + '/ro', 0o444); r = go(['check', p, '--progress', W + '/ro']); say('check, progress file read-only: rc', r.rc); say(W)
