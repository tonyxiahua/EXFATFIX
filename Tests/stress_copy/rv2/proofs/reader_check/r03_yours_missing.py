import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# A copy that the person has edited (YOURS), or that stays because the source is empty now (EMPTY_NOW), is lost later.  Does "verify" see that?
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    W = newdir('r03', base); R = random.Random(3); src, dst, log = W + '/src', W + '/dst', W + '/log'; print('---', fs)
    for n in ('edit.prproj', 'notes.txt', 'film.mov'): put(src, 'Job/' + n, R.randbytes(3000))
    r = run(copy_args(src, dst, log)); print('   copy + verify:', brief(r))
    with open(dst + '/Job/edit.prproj', 'ab') as f: f.write(b'the cut of three weeks')         # the person goes on working in the copy
    put(src, 'Job/notes.txt', b'', 1_700_100_000)                                             # and the source lost the content of a file
    time.sleep(2.2)
    r = run(copy_args(src, dst, log)); print('   copy + verify again:', brief(r)); print('     ', P(log)); print('      manifest:', [(m[0], m[6]) for m in manifest(log)])
    for n in ('edit.prproj', 'notes.txt'): os.rename(dst + '/Job/' + n, W + '/lost ' + n)
    print('   now both are missing in the copy:', tree(dst))
    for a in ([], ['--fresh']):
        r = run(['verify', dst, '--log', log] + a); print('   verify %s: rc=%d %s' % (' '.join(a), r.rc, r.out.strip()))
    r = run(['verify', dst, '--log', log, '--progress-json']); print('   verify --progress-json: rc=%d %s' % (r.rc, {k: v for k, v in r.last('verified').items() if v}))
