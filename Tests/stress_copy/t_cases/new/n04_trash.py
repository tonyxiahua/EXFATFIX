import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# C4: what is in the disk's Trash when a folder of it cannot be opened
def scen(name, fx):
    W = newdir('n04'); R = random.Random(4); src, dst, log = W + '/src', W + '/dst', W + '/log'
    put(src, 'clip.mov', R.randbytes(100_000)); put(src, '.Trashes/501/deleted film.mov', R.randbytes(200_000)); put(src, '.Trashes/501/Old project/cut 1.prproj', R.randbytes(50_000))
    roots = dict(src=src, dst=dst, log=log); print('---', name)
    r = run(copy_args(src, dst, log), env_for(fx, roots=roots, log=W + '/fx.log') if fx else None); print('  ', brief(r), '%.1f s' % r.secs, '| trashUnread:', r.last('copied').get('trashUnread'))
    print('   problems.tsv:', [x for x in problems(log) if x[0] != 'same_disk']); print('   errors.tsv:', [x[1:] for x in errors(log) if x[1] != 'same_disk']); print('   in the copy:', tree(dst))
scen('all readable', None)
scen('.Trashes/501 cannot be opened: EIO, every time', 'op=opendir,ends=/.Trashes/501,err=5')
scen('.Trashes/501 cannot be opened: EINVAL, every time (what macOS says for a folder beyond 16 TiB)', 'op=opendir,ends=/.Trashes/501,err=22')
scen('.Trashes/501 cannot be opened: EACCES, every time', 'op=opendir,ends=/.Trashes/501,err=13')
scen('.Trashes itself cannot be opened: EIO, every time', 'op=opendir,ends=/.Trashes,err=5')
scen('a folder inside: .Trashes/501/Old project EINVAL', 'op=opendir,ends=/Old project,err=22')
