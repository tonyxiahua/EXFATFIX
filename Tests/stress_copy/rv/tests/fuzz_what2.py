import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import os
os.environ['EXES'] = 'x'; os.environ['SEED'] = '4'
src = open((_EXFAT_STRESS_HOME + '/rv/tests/fuzz3.py')).read().split('stat = {}; keep = []')[0]
exec(src)
for i in (16, 23, 37, 51, 57, 122, 47, 96, 134, 195, 213, 230, 14, 53, 78, 143, 179, 192): say(i, mutate(random.Random(4 * 1000003 + i))[1])
