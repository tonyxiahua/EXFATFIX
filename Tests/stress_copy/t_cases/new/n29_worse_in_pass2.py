import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# A dying disk: in the first pass 4 KiB of a large file cannot be read; when the file's turn comes again at the end, much more of that place is unreadable.
# What of the bytes that had been read in the first pass is in the copy?
W = newdir('n29'); R = random.Random(29); src, dst, log = W + '/src', W + '/dst', W + '/log'; film = R.randbytes(40 * MB); put(src, 'film.mov', film); put(src, 'other.mov', R.randbytes(1000))
roots = dict(src=src, dst=dst, log=log); G = W + '/second_pass'
fx = 'op=opendir,exact=%s,skip=1,err=0,count=1,touch=%s;op=pread,path=/src/film.mov,from=%d,to=%d,err=5;op=pread,path=/src/film.mov,from=%d,to=%d,err=5,gate=%s' % (src, G, 10 * MB, 10 * MB + 4096, 8 * MB, 16 * MB, G)
r = run(copy_args(src, dst, log), env_for(fx, None, roots, W + '/fx.log'), 600); print(brief(r), '%.0f s' % r.secs); print('problems.tsv:', [p for p in problems(log) if p[0] != 'same_disk']); print('errors.tsv:', [e[1:] for e in errors(log) if e[1] != 'same_disk'])
b = get(dst + '/film.mov'); z = [i for i in range(0, len(film), 4096) if b[i:i + 4096] != film[i:i + 4096]]
print('film.mov in the copy: %d bytes wrong (zeros) from %.3f MiB to %.3f MiB; read without an error in the first pass: all but 4096' % (len(z) * 4096, z[0] / MB, (z[-1] + 4096) / MB) if z else 'the same as the source')
