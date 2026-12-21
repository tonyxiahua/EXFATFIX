# v3_check_outage.py DIR AFTER_SECONDS: framecheck reads a whole, good video from a disk image that is pulled out meanwhile; what does it say?
import os as _os_env; _EXFAT_REPO = _os_env.environ.get("EXFAT_REPO") or _os_env.sys.exit("set EXFAT_REPO first, see Tests/README.md")
import os, sys, subprocess, time, signal, json
D, after = sys.argv[1], float(sys.argv[2]); P = os.environ.get('TOOLS', (_EXFAT_REPO + '/VideoTools/bin')) + '/'; mnt = D + '/mnt'
r = subprocess.run(['hdiutil', 'attach', '-nobrowse', '-noverify', D + '/vid2.dmg', '-mountpoint', mnt], capture_output=True, text=True); assert r.returncode == 0, r.stderr
dev = [l.split()[0] for l in r.stdout.splitlines() if l.startswith('/dev/')][0]
p = subprocess.Popen([P + 'framecheck', mnt + '/good.mov'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT); time.sleep(after); p.send_signal(signal.SIGSTOP); running = p.poll() is None
d = subprocess.run(['hdiutil', 'detach', '-force', dev], capture_output=True, text=True); p.send_signal(signal.SIGCONT); out = p.communicate()[0].decode(errors='replace').strip().split('\n')
j = json.loads(out[-1]); print('pulled after %.2f s (still running: %s): rc %d ok %s opened %s cut %s errors %s read_errors %s until %s' % (after, running, p.returncode, j['ok'], j['opened'], j['cut'], j['errors'], j['read_errors'], j['decoded_until']), [(s['type'], s['packets'], s['frames'], s['errors']) for s in j['streams']], j['messages'][:4], len(j['messages']))
if os.path.exists(dev): subprocess.run(['hdiutil', 'detach', dev], capture_output=True)
