import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# Something in the disk's Trash cannot be read.  The person copies again and this time says: leave the Trash out.
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
for what, fx in (('cannot be opened', 'op=open,path=/src/.Trashes/501/old.mov,err=5'), ('has a bad spot', 'op=pread,path=/src/.Trashes/501/old.mov,from=4096,to=8192,err=5')):
    W = newdir('r11', SCR); R = random.Random(11); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
    put(src, 'Reel/a.mov', R.randbytes(1000)); put(src, '.Trashes/501/old.mov', R.randbytes(100_000)); put(src, '.Trashes/501/fine.mov', R.randbytes(100))
    r = run(copy_args(src, dst, log), env_for(fx, None, roots)); print('--- old.mov in the Trash %s: %s\n     %s' % (what, brief(r), P(log)))
    for k in (2, 3): r = run(copy_args(src, dst, log, more=['--no-trash']), env_for(fx, None, roots)); print('    run %d, Trash left out: %s\n     %s' % (k, brief(r), P(log)))
    r = run(['verify', dst, '--log', log]); print('    verify: rc=%d %s' % (r.rc, r.out.strip().replace('\n', ' | ')))
