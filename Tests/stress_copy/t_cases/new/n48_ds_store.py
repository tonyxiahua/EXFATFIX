import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# The Finder keeps the view of every folder in ".DS_Store".  The disk has such files; the person opens the copy in the Finder, which then writes its own .DS_Store there.
P = lambda: [p for p in problems(log) if p[0] != 'same_disk']
W = newdir('n48', SCR + '/new'); R = random.Random(48); src, dst, log = W + '/src', W + '/dst', W + '/log'
for d in ('Reel 1', 'Reel 2'): put(src, d + '/clip.mov', R.randbytes(5000)); put(src, d + '/.DS_Store', R.randbytes(6148))
print('copy --verify               :', brief(run(copy_args(src, dst, log))), P())
put(dst, 'Reel 1/.DS_Store', R.randbytes(6148), None)          # what the Finder does when the folder "Reel 1" of the copy is opened and its view changed
r = run(['verify', dst, '--log', log, '--fresh']); print('verify --fresh              : rc=%d %s' % (r.rc, r.out.strip().replace('\n', ' | ')))
r = run(copy_args(src, dst, log)); print('copy --verify               :', brief(r), P()); print('   in the copy:', sorted(tree(dst)))
put(dst, 'Reel 1/.DS_Store', R.randbytes(6148), None)
r = run(copy_args(src, dst, log)); print('Finder again, copy --verify :', brief(r), P()); r = run(['verify', dst, '--log', log, '--fresh']); print('verify --fresh              : rc=%d %s' % (r.rc, r.out.strip().replace('\n', ' | ')))
