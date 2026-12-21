import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# The first copy (disk A) was made and verified.  Then the same command with another disk (B) and the same --log.  On B somebody's Finder copy broke off: one file is cut, one is older.
def P(log): return [p for p in problems(log) if p[0] != 'same_disk']
W = newdir('n35b', SCR + '/new'); R = random.Random(35); src, A, B_, log = W + '/src', W + '/disk A', W + '/disk B', W + '/log'
for i in range(4): put(src, 'Reel/clip%d.mov' % i, R.randbytes(20_000))
put(B_, 'Reel/clip0.mov', get(src + '/Reel/clip0.mov')[:7000], 1.75e9); put(B_, 'Reel/clip1.mov', b'another film', 1.6e9)
print('copy --verify to A:', brief(run(copy_args(src, A, log))))
r = run(copy_args(src, B_, log, verify=False)); print('copy to B         :', brief(r), P(log), 'result.json code', result(log).get('code')); print('   on B, not the same as the source:', compare(src, B_))
r = run(copy_args(src, B_, log)); print('copy --verify to B:', brief(r), P(log)); print('   on B, not the same as the source:', compare(src, B_))
r = run(copy_args(src, B_, log)); print('once more         :', brief(r), P(log)); print('   on B, not the same as the source:', compare(src, B_))
