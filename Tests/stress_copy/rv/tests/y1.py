import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
say('pathconf case sensitive: Rescue', os.pathconf(C, 11), '| scratch', os.pathconf(S, 11))
# a) R01 fix: does the damaged copy pile up over several runs?
W = place('y1a'); src, dst, log = W + '/src', W + '/dst', W + '/log'
good = random.Random(1).randbytes(2_000_000); wr(src + '/clip.mov', good)
bad = ['pread|p=/src/clip.mov|a=8192|b=12288|err=5']
for k in (1, 2, 3, 4):
    if k == 2: wr(dst + '/clip.mov', good)                     # the person puts the good one there
    r = copy(src, dst, log, bad, verify=False); say('run', k, brief(r), tree(dst))
say('good one anywhere', [f for f in os.listdir(dst) if rd(dst + '/' + f) == good])
# b) a person's good copy there and then the bad spot is gone
r = copy(src, dst, log, verify=True); say('run 5, no bad spot', brief(r), tree(dst))
# c) manifest after a name that changes only in case
W = place('y1c'); src, dst, log = W + '/src', W + '/dst', W + '/log'
wr(src + '/S/Clip.mov', b'a' * 3000); wr(src + '/z', b'z'); copy(src, dst, log)
os.rename(src + '/S/Clip.mov', src + '/S/clip.tmp'); os.rename(src + '/S/clip.tmp', src + '/S/clip.mov'); wr(src + '/S/clip.mov', b'b' * 3100, 1700009000.0)
r = copy(src, dst, log); say('case change', brief(r), tree(dst)); say(manifest(log))
v = verify(dst, log, True); say('fresh', v.rc, v.out.strip().replace('\n', ' | '))
