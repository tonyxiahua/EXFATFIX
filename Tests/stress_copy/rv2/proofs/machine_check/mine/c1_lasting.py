# C1 with a lasting bad spot under the DAMAGED copy, while the source can be read completely again.  The bad spot belongs to the file, not to its name:
# the rule is only used as long as the file that run 1 has made lies at its place (and, where the program moves it away in the middle of a run, N times: argument)
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
N = int(sys.argv[1]) if len(sys.argv) > 1 else -1
BAD = 'op=pread,root=src,ends=/src/DCIM/clip.mov,from=100000,to=104096,err=5'
LAST = 'op=pread,root=dst,ends=/dst/DCIM/clip.mov,from=2000000,to=2004096,count=%d,err=5' % N
c = Case('c1_lasting'); c.put('DCIM/clip.mov', data(1, 3_000_000)); p = c.dst + '/DCIM/clip.mov'; c.run('copy', fx=BAD, quiet=True); old = os.lstat(p).st_ino
print('   the source can be read completely now; the copy that run 1 made has a bad spot of its own, for ever')
for i in range(2, 6): c.run('copy', fx=LAST if os.lstat(p).st_ino == old else None)
print('   the copy is the same as the source: %s; last line of the list: %s' % (rd(c.src + '/DCIM/clip.mov') == rd(p), [x[0] for x in c.rows('copy.manifest.tsv') if x[6] == 'DCIM/clip.mov'][-1])); c.tree()
