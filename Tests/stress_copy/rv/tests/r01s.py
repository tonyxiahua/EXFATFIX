import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
rnd = random.Random(101)
def clean(p): return [x for x in p if 'same_disk' not in x]
for tag, inj1, inj2 in (('SHORT both times (reading ends early)', 'pread|p=/src/clip.mov|a=1000000|b=99999999|eof=1', 'pread|p=/src/clip.mov|a=1000000|b=99999999|eof=1'),
                        ('SHORT, then nothing can be read at all (ends at once)', 'pread|p=/src/clip.mov|a=1000000|b=99999999|eof=1', 'pread|p=/src/clip.mov|a=0|b=99999999|eof=1'),
                        ('SHORT, then even shorter', 'pread|p=/src/clip.mov|a=1000000|b=99999999|eof=1', 'pread|p=/src/clip.mov|a=8192|b=99999999|eof=1')):
    W = place('r01s'); src, dst, log = W + '/src', W + '/dst', W + '/log'; g = wr(src + '/clip.mov', rnd.randbytes(3_000_000)); wr(src + '/b.txt', b'b')
    r = copy(src, dst, log, inj1); say('==', tag, '\n   run 1', brief(r), clean(problems(log)), tree(dst)); os.rename(dst + '/clip.mov', W + '/short_one'); wr(dst + '/clip.mov', g)
    r = copy(src, dst, log, inj2); say('   good file put there (same date); run 2', brief(r), clean(problems(log)), tree(dst), '| good one anywhere', any(h(os.path.join(a, f)) == h(g) for a, _, fs in os.walk(dst) for f in fs))
