import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# The person makes a checked file of the copy shorter (deletes some lines).  verify says?  And the next copy?
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
for what in ('longer', 'shorter'):
    W = newdir('r21', SCR); src, dst, log = W + '/src', W + '/dst', W + '/log'; text = b''.join(b'scene %d: interior, day\n' % i for i in range(100)); put(src, 'script.txt', text); put(src, 'b.mov', b'b' * 100)
    r = run(copy_args(src, dst, log)); open(dst + '/script.txt', 'wb').write(text.replace(b'day', b'evening') if what == 'longer' else text.replace(b'interior, ', b'')); mine = get(dst + '/script.txt'); time.sleep(0.1)
    r = run(['verify', dst, '--log', log]); print('--- the person made script.txt %s; verify: rc=%d %s' % (what, r.rc, r.out.strip().replace('\n', ' | ')))
    r = run(copy_args(src, dst, log)); print('    then copy --verify: %s %s; the person\'s text is in: %s' % (brief(r), P(log), [f for f in tree(dst) if get(dst + '/' + f) == mine]))
    W = newdir('r21', SCR); src, dst, log = W + '/src', W + '/dst', W + '/log'; put(src, 'script.txt', text); put(src, 'b.mov', b'b' * 100); r = run(copy_args(src, dst, log)); open(dst + '/script.txt', 'wb').write(mine); time.sleep(0.1)
    r = run(copy_args(src, dst, log)); print('    without that verify in between, copy --verify: %s %s; the person\'s text is in: %s' % (brief(r), P(log), [f for f in tree(dst) if get(dst + '/' + f) == mine]))
