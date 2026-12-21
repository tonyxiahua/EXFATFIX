import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
src = open(C + '/tests/r05.py').read().replace("place('r05', True)", "place('r33big', True)").replace("Vol(W + '/a.img'", "Big(W + '/a.img'")
import re
src = re.sub(r"Vol\(W \+ '/([a-g])\.img'", r"Big(W + '/\1.img'", src).replace('CS = 32768', 'CS = 1 << 20').replace("rnd = random.Random(105)", "rnd = random.Random(105)\ndef Big(p, **k): return Vol(p, size=2 ** 44 + (8 << 30), cs=1 << 20, **k)")
# folders must need several clusters of 1 MiB: many empty entries in front would change the numbers, so keep only the cases that fit
keep = src.split("# 1 folder of 3 clusters")[0] + "\n# 3" + src.split("\n# 3")[1].split("# 4 chain of the root")[0] + "\n# 5" + src.split("\n# 5")[1].split("# 6 one zeroed")[0] + "\n# 6" + src.split("\n# 6")[1].split("# 7 the chain")[0] + "\nsay(W)\n"
exec(keep)
# 4b / 7b with 1 MiB clusters: folders with > 1 MiB of entries (empty files)
say('== 4b root of 2 clusters, chain cut after the 1st (>16 TiB)'); v = Big(W + '/h.img', rootclusters=2); v.root(*[ent('r%05d.jpg' % i) for i in range(11500)], *[v.file('late%d.mov' % i, rnd.randbytes(5000)) for i in range(5)]); v.fat(v.rootc, 0); v.done(); chk('h'); ext('h', [('r%05d.jpg' % i, 0) for i in range(11500)])
say('== 7b folder of 2 clusters by its size, end mark after the 1st (>16 TiB)'); v = Big(W + '/i.img'); inside = b''.join(ent('r%05d.jpg' % i) for i in range(11500)) + b''.join(v.file('late%d.mov' % i, rnd.randbytes(5000)) for i in range(5)); e = v.folder('DCIM', inside); v.fat(v.last, 0xFFFFFFFF); v.root(e); v.done(); chk('i'); ext('i', [('DCIM/r%05d.jpg' % i, 0) for i in range(11500)])
say(W)
