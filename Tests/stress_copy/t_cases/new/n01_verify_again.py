import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# C1: a verify that was finished is asked for again.  In between the copy went bad / files were lost.
W = newdir('n01'); R = random.Random(1); src, dst, log = W + '/src', W + '/dst', W + '/log'
for i in range(5): put(src, 'Reel/clip%d.mov' % i, R.randbytes(300_000 + i))
r = run(copy_args(src, dst, log)); print('copy --verify         :', brief(r))
flip(dst + '/Reel/clip0.mov', 5000)                                       # one byte wrong, size and date as before
with open(dst + '/Reel/clip1.mov', 'r+b') as f: f.truncate(0)             # empty now (what a disk error / fsck leaves)
os.rename(dst + '/Reel/clip2.mov', W + '/clip2_gone.mov')                 # not there any more
os.rename(dst + '/Reel/clip3.mov', W + '/clip3_gone.mov')
print('now: clip0 one byte wrong, clip1 has 0 bytes, clip2 and clip3 are gone')
r = run(['verify', dst, '--log', log]); print('verify                : rc=%d %s' % (r.rc, r.out.strip()))
r = run(['verify', dst, '--log', log, '--progress-json']); print('verify --progress-json: rc=%d %s' % (r.rc, {k: r.last('verified').get(k) for k in VK + ('code', 'copyFinished')}))
r = run(['verify', dst, '--log', log, '--fresh']); print('verify --fresh        : rc=%d %s' % (r.rc, r.out.strip().split('\n')[-1]))
W = newdir('n01'); src, dst, log = W + '/src', W + '/dst', W + '/log'
for i in range(5): put(src, 'Reel/clip%d.mov' % i, R.randbytes(300_000 + i))
r = run(copy_args(src, dst, log)); print('second case, copy --verify:', brief(r))
flip(dst + '/Reel/clip0.mov', 5000)
with open(dst + '/Reel/clip1.mov', 'r+b') as f: f.truncate(0)
print('now: clip0 one byte wrong, clip1 has 0 bytes')
r = run(copy_args(src, dst, log)); print('copy --verify again   :', brief(r)); print('   problems.tsv:', problems(log)); print('   differences to the source:', compare(src, dst))
