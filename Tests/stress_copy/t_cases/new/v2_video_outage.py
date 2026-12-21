# v2_video_outage.py DIR AT [phase]: untrunc reads the broken video from a disk image that is pulled out when it is at AT percent; what do it and framecheck say?
import os as _os_env; _EXFAT_REPO = _os_env.environ.get("EXFAT_REPO") or _os_env.sys.exit("set EXFAT_REPO first, see Tests/README.md")
import os, sys, subprocess, time, signal, json
D, at = sys.argv[1], float(sys.argv[2]); P = os.environ.get('TOOLS', (_EXFAT_REPO + '/VideoTools/bin')) + '/'; mnt = D + '/mnt'; out = D + '/out1/pulled_%d_%d.mov' % (at, os.getpid())
r = subprocess.run(['hdiutil', 'attach', '-nobrowse', '-noverify', D + '/vid.dmg', '-mountpoint', mnt], capture_output=True, text=True); assert r.returncode == 0, r.stderr
dev = [l.split()[0] for l in r.stdout.splitlines() if l.startswith('/dev/')][0]
p = subprocess.Popen([P + 'untrunc', '-n', '-dst', out, D + '/out1/ref.mov', mnt + '/broken.mov'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
buf = b''; t0 = time.time()
while True:
    x = p.stdout.read(64)
    if not x: break
    buf += x; last = buf.replace(b'\r', b'\n').split(b'\n')[-2:]
    pc = [float(l.strip()[:-1]) for l in last if l.strip().endswith(b'%') and l.strip()[:-1].replace(b'.', b'').isdigit()]
    if pc and max(pc) >= at:
        p.send_signal(signal.SIGSTOP); time.sleep(.2)
        d = subprocess.run(['hdiutil', 'detach', '-force', dev], capture_output=True, text=True); print('pulled at', max(pc), '%:', d.returncode, d.stdout.strip()[:60])
        p.send_signal(signal.SIGCONT); break
buf += p.stdout.read(); p.wait(); said = buf.decode(errors='replace'); print('untrunc rc', p.returncode, '%.1f s' % (time.time() - t0), 'output', os.path.getsize(out) if os.path.exists(out) else None)
for l in buf.decode(errors='replace').replace('\r', '\n').split('\n'):
    if any(w in l for w in ('rror', 'ound ', 'uration', 'aving')): print('   ', l[:160])
if os.path.exists(out):
    c = subprocess.run([P + 'framecheck', out], capture_output=True, text=True).stdout.strip().split('\n')[-1]; j = json.loads(c); print('framecheck: ok', j['ok'], 'until', j['decoded_until'], [(s['type'], s['frames'], s['errors']) for s in j['streams']], j['messages'][:2])
if os.path.exists(dev): subprocess.run(['hdiutil', 'detach', dev], capture_output=True)
