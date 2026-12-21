exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/t_cases/c.py').read())
# C5: something could not be read in the first pass and is not in the listing of the second one (a disk that loses entries)
def scen(name, fx, big=False):
    W = newdir('n05'); R = random.Random(5); src, dst, log = W + '/src', W + '/dst', W + '/log'
    put(src, 'Reel/a.mov', R.randbytes(100_000)); put(src, 'Reel/film.mov', R.randbytes(40 * MB if big else 300_000)); put(src, 'Reel/Day 2/c1.mov', R.randbytes(100_000)); put(src, 'Reel/Day 2/c2.mov', R.randbytes(100_000))
    roots = dict(src=src, dst=dst, log=log); print('---', name)
    r = run(copy_args(src, dst, log), env_for(fx, roots=roots, log=W + '/fx.log')); print('  ', brief(r), '%.1f s' % r.secs)
    print('   problems.tsv:', [x for x in problems(log) if x[0] != 'same_disk']); print('   errors.tsv:', [x[1:] for x in errors(log) if x[1] != 'same_disk'])
    print('   manifest:', [(m[0], m[6]) for m in manifest(log)]); print('   in the copy:', tree(dst)); print('   differences to the source:', [x for x in compare(src, dst) if 'DATE' not in x[0]])
    r = run(['verify', dst, '--log', log, '--fresh']); print('   verify --fresh: rc=%d %s' % (r.rc, r.out.strip().split('\n')[-1]))
# the listing of "Reel" is right in pass 1 and lacks one name in pass 2 (the entries of a folder are read once per pass)
scen('film.mov cannot be opened in pass 1; the listing of pass 2 lacks it', 'op=open,path=/src/Reel/film.mov,err=5;op=readdir,ends=/src/Reel,hide=film.mov,skip=7')
scen('folder "Day 2" cannot be listed in pass 1; the listing of pass 2 lacks it', 'op=opendir,ends=/src/Reel/Day 2,err=5;op=readdir,ends=/src/Reel,hide=Day 2,skip=7')
scen('40 MB film with a bad spot in pass 1 (pieces are kept); the listing of pass 2 lacks it', 'op=pread,path=/src/Reel/film.mov,from=20000000,to=20004096,err=5;op=readdir,ends=/src/Reel,hide=film.mov,skip=7', big=True)
