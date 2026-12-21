import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
rnd = random.Random(13); W = place('z7'); src, dst, log = W + '/src', W + '/dst', W + '/log'
for i in range(20): wr(src + '/D/f%02d.mov' % i, rnd.randbytes(5000))
wr(src + '/t.txt', b't')
for e, nm in ((C + '/orig/.build/debug/exfat-doctor', 'unchanged'), (C + '/fixtry/.build/debug/exfat-doctor', 'with the fix')):
    d, l = dst + nm[0], log + nm[0]; r = copy(src, d, l, ['readdir|end=/src/D|skip=10|err=5'], exe=e); say(nm, brief(r), problems(l)[:1], len([x for x in tree(d) if x.startswith('D/')]), 'of 20 in the copy')
    r = copy(src, d, l, exe=e); say('   next run without the fault', brief(r), len([x for x in tree(d) if x.startswith('D/')]), 'of 20')
