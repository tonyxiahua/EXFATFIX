import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
R = random.Random(13)
def world(n):
    W = newdir(n); return W, W + '/src', W + '/dst', W + '/log'
def P(log): return [x for x in problems(log) if x[0] != 'same_disk']

print('--- C13: the copy of a file has holes (bad spots); then the file becomes empty on the source')
W, src, dst, log = world('n13'); film = R.randbytes(400_000); p = put(src, 'film.mov', film); put(src, 'x.txt', b'x')
roots = dict(src=src, dst=dst, log=log)
r = run(copy_args(src, dst, log), env_for('op=pread,path=/src/film.mov,from=100000,to=200000,err=5', roots=roots)); print('   1st run:', brief(r), P(log))
open(p, 'wb').close(); os.utime(p, (1.70001e9, 1.70001e9))
r = run(copy_args(src, dst, log, verify=False)); print('   2nd run, film.mov has 0 bytes now; copy without --verify:', brief(r), P(log)); print('      result.json:', result(log), '| film.mov in the copy: %d bytes, right: %s' % (os.path.getsize(dst + '/film.mov'), get(dst + '/film.mov') == film))
r = run(copy_args(src, dst, log)); print('   3rd run, with --verify:', brief(r), P(log))

print('--- C14: the log disk is full when the second copy begins; the result of the first one stays')
W, src, dst, log = world('n14'); put(src, 'a.mov', R.randbytes(1000))
r = run(copy_args(src, dst, log)); print('   1st run:', brief(r)); put(src, 'b.mov', R.randbytes(200_000)); put(src, 'c.mov', R.randbytes(200_000))
roots = dict(src=src, dst=dst, log=log)
r = run(copy_args(src, dst, log), env_for('op=*,root=log,npath=.log,path=copy.result,err=28;op=write,root=log,err=28;op=pwrite,root=log,err=28', roots=roots, log=W + '/fx.log')); print('   2nd run, log disk full:', brief(r), r.logs()[-2:]); print('      result.json:', result(log), '| in the copy:', tree(dst))
r = run(['verify', dst, '--log', log]); print('   verify, there is room again: rc=%d %s' % (r.rc, r.out.strip()))

print('--- C15: the person repaired a link in the copy')
W, src, dst, log = world('n15'); put(src, 'a.mov', R.randbytes(1000)); os.symlink('/Volumes/OldDisk/Footage', src + '/Footage')
r = run(copy_args(src, dst, log)); print('   1st run:', brief(r)); os.rename(dst + '/Footage', W + '/old link'); os.symlink('../New place/Footage', dst + '/Footage'); put(src, 'new.mov', b'x' * 100)
r = run(copy_args(src, dst, log)); print('   link in the copy changed to "../New place/Footage", then copied again:', brief(r), '-> the link is now %r' % os.readlink(dst + '/Footage'), '| problems.tsv:', P(log), '| in the copy:', sorted(os.listdir(dst)))

print('--- C17: 999 names are taken')
W, src, dst, log = world('n17'); put(src, 'a.txt', b'from the disk')
put(dst, 'a.txt', b'mine')
for k in range(1, 1000): put(dst, 'a (原来就在这里的 %d).txt' % k, b'number %d' % k)
r = run(copy_args(src, dst, log)); c = contents(dst); print('  ', brief(r), '| files: %d of 1001; number 999 still there: %s; "mine": %s' % (len(tree(dst)), c.get(hashlib.sha256(b'number 999').hexdigest()), c.get(hashlib.sha256(b'mine').hexdigest())))
