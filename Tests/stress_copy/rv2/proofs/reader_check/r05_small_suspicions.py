import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
import plistlib
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
TAG = 'com.apple.metadata:_kMDItemUserTags'
def tags(p): return {k: plistlib.loads(v) for k, v in xattrs(p).items() if k == TAG}
R = random.Random(5)
def setup():
    W = newdir('r05', SCR); return W, W + '/src', W + '/dst', W + '/log'
# S6: a file that cannot be read is left out with --skip at the next run
W, src, dst, log = setup(); roots = dict(src=src, dst=dst, log=log)
put(src, 'Reel/a.mov', R.randbytes(1000)); put(src, 'Reel/bad.mov', R.randbytes(1000))
r = run(copy_args(src, dst, log), env_for('op=open,path=/src/Reel/bad.mov,err=5', None, roots)); print('--- bad.mov cannot be opened:', brief(r), P(log))
r = run(copy_args(src, dst, log, more=['--skip', 'Reel/bad.mov'])); print('    with --skip Reel/bad.mov:', brief(r), P(log))
# S5: half a copy of a new version is there, then the old version is back on the source
W, src, dst, log = setup(); roots = dict(src=src, dst=dst, log=log)
old = R.randbytes(1000); p = put(src, 'film.mov', old, 1_700_000_000); put(src, 'b.mov', b'b' * 500)
r = run(copy_args(src, dst, log)); print('--- first copy:', brief(r))
keep = W + '/old version'; os.rename(p, keep); put(src, 'film.mov', random.Random(6).randbytes(40 * MB), 1_750_000_000)
p = start(copy_args(src, dst, log), env_for('op=pread,path=/src/film.mov,err=0,delay=700', None, roots)); t0 = time.time(); time.sleep(2.5); p.send_signal(15); r = finish(p, t0); print('    a new version of 40 MB, stopped half way:', brief(r), tree(dst))
os.rename(src + '/film.mov', W + '/new version'); os.rename(keep, src + '/film.mov')
r = run(copy_args(src, dst, log)); print('    the old version is back on the source:', brief(r), P(log), 'differences:', compare(src, dst))
r = run(copy_args(src, dst, log)); print('    again:', brief(r), P(log))
# S8: the person changes the tag of a folder in the copy; the source folder has a tag, too
W, src, dst, log = setup()
put(src, 'Day 1/a.mov', R.randbytes(1000)); setx(src + '/Day 1', TAG, plistlib.dumps(['Red\n6'], fmt=plistlib.FMT_BINARY)); setx(src + '/Day 1/a.mov', TAG, plistlib.dumps(['Red\n6'], fmt=plistlib.FMT_BINARY)); os.utime(src + '/Day 1', (1.7e9,) * 2)
r = run(copy_args(src, dst, log)); print('--- tags on the source', brief(r), tags(dst + '/Day 1'), tags(dst + '/Day 1/a.mov'))
for f in ('/Day 1', '/Day 1/a.mov'): setx(dst + f, TAG, plistlib.dumps(['Done\n2', 'Green\n2'], fmt=plistlib.FMT_BINARY))
print('    the person gives both other tags in the copy:', tags(dst + '/Day 1'), tags(dst + '/Day 1/a.mov'))
r = run(copy_args(src, dst, log)); print('    copy again:', brief(r), tags(dst + '/Day 1'), tags(dst + '/Day 1/a.mov'), P(log))
