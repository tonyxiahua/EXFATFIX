import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
# R03 + R04: what a second verify / a second copy --verify says about copies that were deleted, cut, emptied, changed after the first verify
W = place('r03'); rnd = random.Random(103); src, dst, log = W + '/src', W + '/dst', W + '/log'
g = {n: wr(src + '/' + n, rnd.randbytes(400_000)) for n in ('gone.mov', 'empty.mov', 'cut.mov', 'flip.mov', 'fine.mov')}
r = copy(src, dst, log); say('copy --verify', brief(r))
os.rename(dst + '/gone.mov', W + '/gone_away.mov')
for n, k in (('empty.mov', 0), ('cut.mov', 90_000)):
    with open(dst + '/' + n, 'r+b') as f: f.truncate(k)
d = bytearray(g['flip.mov']); d[5] ^= 255; wr(dst + '/flip.mov', bytes(d))
for what in ('verify', 'verify again'):
    v = verify(dst, log); say(what, ': rc', v.rc, '|', v.out.strip())
r = copy(src, dst, log); say('copy --verify again:', brief(r)); say('  ', problems(log)); say('  ', tree(dst)); say('   result.json', result(log))
say('   right now:', {n: os.path.exists(dst + '/' + n) and rd(dst + '/' + n) == g[n] for n in g})
v = verify(dst, log); say('verify : rc', v.rc, '|', v.out.strip())
v = verify(dst, log, True); say('verify --fresh: rc', v.rc, '|', v.out.strip().replace('\n', ' / '))
# after the fresh verify has found them: does a copy repair them?
r = copy(src, dst, log); say('copy --verify after --fresh:', brief(r)); say('   right now:', {n: os.path.exists(dst + '/' + n) and rd(dst + '/' + n) == g[n] for n in g}); say('  ', problems(log), tree(dst)); say(W)
