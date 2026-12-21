# N3: what the guard must not break.  exFAT source; a clip is DAMAGED; a repair of the disk cuts it short, and the time zone of the Mac is another one now (all dates
# of the disk one hour earlier).  That is the same clip, shorter: it must be called SHRUNK, not OK.
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
T = 1_700_000_000
c = Case('n3_zone'); d = data(1, 300_000); c.put('DCIM/C0001.MP4', d, T); c.put('DCIM/a.mov', data(2, 5000), T + 7200)
c.run('copy', fake='exfat', fx='op=pread,root=src,ends=/src/DCIM/C0001.MP4,from=100000,to=104096,err=5', quiet=True)
with open(c.src + '/DCIM/C0001.MP4', 'r+b') as f: f.truncate(200_000)
for n, t in (('C0001.MP4', T), ('a.mov', T + 7200)): os.utime(c.src + '/DCIM/' + n, (t - 3600, t - 3600)); s = os.stat(c.src + '/DCIM/' + n); print('   %s: made %d s, changed %d s earlier than before' % (n, t - s.st_birthtime, t - s.st_mtime))
for i in range(2): c.run('copy', fake='exfat')
