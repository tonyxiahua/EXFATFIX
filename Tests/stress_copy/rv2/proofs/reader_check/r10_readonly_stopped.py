import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# A large file with the permissions r--r--r-- on an APFS/HFS+ source.  A part of the disk was copied with Finder before, so the same file lies in the destination already:
# the copier reads the file, gives the temporary file its permissions, then compares it with the one that is there.  The person presses stop in that moment.
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
def part(dst):
    out = []
    for f in tree(dst):
        if 'partial' in f:
            try: s = os.stat(dst + '/' + f); out.append((f, '%o' % (s.st_mode & 0o777), s.st_size))
            except OSError: pass
    return out
for mode in (0o444, 0o644):
    W = newdir('r10', None); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
    film = random.Random(10).randbytes(40 * MB); p = put(src, 'Reel/film.mov', film); os.chmod(p, mode); put(src, 'Reel/b.mov', b'b' * 1000); q = put(dst, 'Reel/film.mov', film); os.chmod(q, mode)
    print('=== permissions on the source %o' % mode)
    p = start(copy_args(src, dst, log), env_for('op=pread,path=/dst/Reel/film.mov,npath=partial,err=0,delay=1500', None, roots)); t0 = time.time()
    while p.poll() is None:
        x = part(dst)
        if x and x[0][1] == '%o' % mode and x[0][2] == 40 * MB and time.time() - t0 > 1.5: break
        time.sleep(0.02)
    time.sleep(0.3); p.send_signal(15); r = finish(p, t0); print('stopped while it was compared with the file that is there:', brief(r), '| left:', part(dst))
    for k in (1, 2, 3):
        r = run(copy_args(src, dst, log)); print('run %d afterwards, nothing disturbs it: %s\n     %s | left: %s | right: %s' % (k, brief(r), P(log), part(dst), compare(src, dst)))
