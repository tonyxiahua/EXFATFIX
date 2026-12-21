exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs/reader_check/c.py').read())
# m6, my own: a text that the person made shorter, and a film that an accident cut short (newer date both).  verify in between, then copy.
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    W = newdir('x11', base); R = random.Random(11); src, dst, log = W + '/disk', W + '/copy', W + '/log'
    put(src, 'script.txt', b'line one\nline two\nline three\n' * 100); put(src, 'film.mov', R.randbytes(200_000)); a = run(copy_args(src, dst, log)); time.sleep(2.2)
    open(dst + '/script.txt', 'wb').write(b'line one, better\nline three\n' * 50); os.truncate(dst + '/film.mov', 120_000); mine = sha(dst + '/script.txt')
    v = run(['verify', dst, '--log', log]); print(fs, 'verify: rc=%d %s' % (v.rc, v.out.strip().replace('\n', ' | ')[:230]))
    for n in (2, 3):
        r = run(copy_args(src, dst, log)); print('   copy %d: %s\n      %s\n      in the copy: %s; the text of the person: %s; the film is whole: %s' % (n, brief(r), [x for x in problems(log) if x[0] != 'same_disk'], tree(dst), contents(dst).get(mine), sha(src + '/film.mov') == sha(dst + '/film.mov')))
