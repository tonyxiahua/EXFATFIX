import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
rnd = random.Random(12); W = place('z6')
say('== R61 listing breaks off after some names (fix)')
src, dst, log = W + '/src', W + '/dst', W + '/log'
for i in range(20): wr(src + '/D/f%02d.mov' % i, rnd.randbytes(5000))
wr(src + '/t.txt', b't')
src_rule = [l for l in open(C + '/tests/r48.py').read().split('\n') if 'R61' in l or 'readdir' in l]; say('   rule used before:', src_rule[0][:200])
import re
m = re.search(r"'(readdir\|[^']*)'", '\n'.join(src_rule)); rule = m.group(1); rule = re.sub(r'p=[^|]*', 'p=/src/D', rule); say('   rule', rule)
r = copy(src, dst, log, [rule]); say('  ', brief(r), problems(log)[:1], len([x for x in tree(dst) if x.startswith('D/')]), 'of 20 in the copy')
r = copy(src, dst, log); say('   next run without the fault', brief(r), len([x for x in tree(dst) if x.startswith('D/')]), 'of 20 in the copy')
say('== R19 two copies into one folder (fix)')
a, b, d = W + '/a', W + '/b', W + '/both'
for i in range(60): wr(a + '/DCIM/C%04d.MP4' % i, rnd.randbytes(300000)); wr(b + '/DCIM/C%04d.MP4' % i, rnd.randbytes(300000))
p1 = start(['copy', a, d, '--log', W + '/la', '--speed', 'full']); p2 = start(['copy', b, d, '--log', W + '/lb', '--speed', 'full']); o1 = p1.communicate()[0].decode(); o2 = p2.communicate()[0].decode(); say('   rc', p1.returncode, p2.returncode, [x for x in (o1 + o2).split('\n') if '另一个拷贝' in x][:2])
late = a if p1.returncode else b; r = copy(late, d, W + ('/la' if p1.returncode else '/lb')); have = {h(os.path.join(x, f)) for x, _, fs in os.walk(d) for f in fs}
say('   the second one afterwards', brief(r), '| clips of a and b that are nowhere', sum(h(os.path.join(s, 'DCIM', f)) not in have for s in (a, b) for f in os.listdir(s + '/DCIM')))
