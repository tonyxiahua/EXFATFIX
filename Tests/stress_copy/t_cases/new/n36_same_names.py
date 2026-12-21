import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# names that meet in the copy
def P(log): return [p for p in problems(log) if p[0] != 'same_disk']
def show(r, src, dst, log, t): print('   %s: %s %s' % (t, brief(r), P(log)[:6])); have = contents(dst); miss = [k for k, st in items(src).items() if stat.S_ISREG(st.st_mode) and sha(src + '/' + k) not in have]; print('      contents of the source that are nowhere in the copy:', miss); print('      in the copy:', sorted(tree(dst)))
print('--- A: the source is itself a copy made by this program (has the folder 原盘废纸篓里的文件) and has something of the same name in its own Trash')
W = newdir('n36', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'
put(src, '原盘废纸篓里的文件/501/old.mov', b'thrown away years ago'); put(src, '原盘废纸篓里的文件/501/only here.mov', b'only there'); put(src, '.Trashes/501/old.mov', b'thrown away yesterday'); put(src, '.Trashes/501/new.mov', b'new in the Trash'); put(src, 'a.mov', b'a')
for k in (1, 2, 3): show(run(copy_args(src, dst, log)), src, dst, log, 'run %d' % k)
print('--- B: a file on the source has the name that this program uses for its temporary file')
W = newdir('n36', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'
put(src, 'film.mov', b'the film'); put(src, 'film.mov.exfatdoctor_partial', b'left by a copy that was stopped'); put(src, 'x.mov.exfatdoctor_partial', b'half of x'); put(src, 'x.mov', b'x')
for k in (1, 2):
    show(run(copy_args(src, dst, log)), src, dst, log, 'run %d' % k)
    put(src, 'film.mov', b'the film, second version', 1_700_100_000); put(src, 'x.mov', b'x, second version', 1_700_100_000)
show(run(copy_args(src, dst, log)), src, dst, log, 'run 3')
