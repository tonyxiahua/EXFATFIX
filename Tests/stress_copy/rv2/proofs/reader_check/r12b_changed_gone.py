exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs/reader_check/c.py').read())
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    W = newdir('r12b', base); src, dst, log = W + '/src', W + '/dst', W + '/log'
    put(src, 'Job/edit.prproj', b'project ' * 400); put(src, 'Job/film.mov', os.urandom(50000)); r = run(copy_args(src, dst, log)); print(fs, 'copy + verify:', brief(r)); time.sleep(1.2)
    open(dst + '/Job/edit.prproj', 'ab').write(b'a day of work in the copy' * 50); v = run(['verify', dst, '--log', log]); print('   the person has worked on edit.prproj in the copy; verify: rc=%d %s' % (v.rc, v.out.strip().replace('\n', ' | ')))
    os.rename(dst + '/Job/edit.prproj', W + '/gone')
    for x in ([], ['--fresh']): v = run(['verify', dst, '--log', log] + x); print('   it is gone; verify %s: rc=%d %s' % (' '.join(x), v.rc, v.out.strip().replace('\n', ' | ')))
