# what the app's copy window says about a copy of 1.2.2 that was finished (or nearly), then started again and stopped early
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
PROBE = SCR + '/place_build/placeprobe'
d = newdir('own3', SCR); s = d + '/src'
for i in range(3000): put(s, 'a%02d/f%04d.bin' % (i // 100, i), bytes([i % 251]) * 10_000, mtime=1_700_000_000 + i)
t, l = d + '/to/DISK', d + '/to/DISK_拷贝记录'; os.makedirs(d + '/to')
def probe(): return subprocess.run([PROBE, d + '/to', 'DISK', s], stdout=subprocess.PIPE, env=PLAIN).stdout.decode().splitlines()[0]
r = new(s, t, l, verify=False); print('1st run to the end: rc', r.rc, brief(r)[:80]); print('   the window:', probe())
for wait in (0.10, 0.2, 0.3):
    p = start(copy_args(s, t, l, verify=False), env=PLAIN); time.sleep(wait); p.send_signal(signal.SIGINT); r = finish(p, time.time())
    print('again, stopped after %.2f s: rc %s %s' % (wait, r.rc, brief(r)[:80])); print('   the window:', probe())
print('really in the copy: %d files, %d bytes' % (len([1 for x in tree(t)]), sum(os.path.getsize(t + '/' + x) for x in tree(t) if os.path.isfile(t + '/' + x))))
print(d)
