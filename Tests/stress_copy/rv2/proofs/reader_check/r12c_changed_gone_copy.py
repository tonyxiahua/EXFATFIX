import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# A project file is in the copy only (deleted on the source); the person goes on working on it there.  Later it is gone from the copy.
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    W = newdir('r12c', base); src, dst, log = W + '/src', W + '/dst', W + '/log'
    put(src, 'Job/edit.prproj', b'project ' * 400); put(src, 'Job/film.mov', os.urandom(50000)); r = run(copy_args(src, dst, log)); print(fs, 'copy 1:', brief(r)); time.sleep(1.2)
    os.rename(src + '/Job/edit.prproj', W + '/deleted on the source'); open(dst + '/Job/edit.prproj', 'ab').write(b'a day of work in the copy' * 50)
    r = run(copy_args(src, dst, log)); print('   worked on in the copy; copy 2:', brief(r), 'changed', r.last('verified').get('changed'))
    os.rename(dst + '/Job/edit.prproj', W + '/gone')
    for n in (3, 4): r = run(copy_args(src, dst, log)); print('   gone from the copy; copy %d: %s changed %s; in the copy: %s' % (n, brief(r), r.last('verified').get('changed'), tree(dst)))
    v = run(['verify', dst, '--log', log, '--fresh']); print('   verify --fresh: rc=%d %s' % (v.rc, v.out.strip().replace('\n', ' | ')))
