import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# run 1: one bad spot, the copy of the film is complete but for 4 KiB (DAMAGED, code 1).  The disk is "repaired": the film is cut behind its first third, date unchanged.  Run 2?
P = lambda: [p for p in problems(log) if p[0] != 'same_disk']
W = newdir('n45d', SCR + '/new'); R = random.Random(48); src, dst, log = W + '/src', W + '/dst', W + '/log'; film = R.randbytes(300_000); put(src, 'Reel/film.mov', film); roots = dict(src=src, dst=dst, log=log)
def good(): b = get(dst + '/Reel/film.mov'); return '%d bytes, %d of them as in the film' % (len(b), sum(len(b[i:i + 4096]) for i in range(0, len(b), 4096) if b[i:i + 4096] == film[i:i + 4096]))
r = run(copy_args(src, dst, log), env_for('op=pread,path=/src/Reel/film.mov,from=200704,to=204800,err=5', None, roots)); print('run 1:', brief(r), P()); print('   film.mov in the copy:', good())
with open(src + '/Reel/film.mov', 'r+b') as f: f.truncate(100_000)
os.utime(src + '/Reel/film.mov', (1_700_000_000, 1_700_000_000))
r = run(copy_args(src, dst, log), env_for(None, None, roots)); print('run 2:', brief(r), P(), 'result.json code', result(log).get('code')); print('   film.mov in the copy:', good(), '| in the folder:', sorted(tree(dst)))
