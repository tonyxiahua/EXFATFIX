import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
rnd = random.Random(13); W = place('z8'); src, dst, log = W + '/src', W + '/dst', W + '/log'
for i in range(20): wr(src + '/D/f%02d.mov' % i, rnd.randbytes(5000))
wr(src + '/t.txt', b't')
for e, nm in ((C + '/orig/.build/debug/exfat-doctor', 'unchanged'), (C + '/fixtry/.build/debug/exfat-doctor', 'with the fix')):
    d, l = dst + nm[0], log + nm[0]; E = {'BRK_DIR': '/src/D', 'BRK_AFTER': '12'}; D = lambda: len([x for x in tree(d) if x.startswith('D/')])
    for k in (1, 2):
        r = copy(src, d, l, lib=C + '/lib/libbrk.dylib', env=E, exe=e); say(nm, 'run', k, brief(r), problems(l)[:1], D(), 'of 20 in the copy')
    r = copy(src, d, l, exe=e); say('   next run without the fault', brief(r), problems(l)[:1], D(), 'of 20')
