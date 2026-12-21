import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# C25: 5 MiB unreadable at the start of a piece of 8 MiB, the other 3 MiB can be read
W = newdir('n32', SCR + '/new'); R = random.Random(32); src, dst, log = W + '/src', W + '/dst', W + '/log'; film = R.randbytes(24 * MB); put(src, 'film.mov', film)
roots = dict(src=src, dst=dst, log=log)
r = run(copy_args(src, dst, log), env_for('op=pread,path=/src/film.mov,from=%d,to=%d,err=5' % (8 * MB, 13 * MB), None, roots, W + '/fx.log'), 600); print(brief(r), '%.0f s' % r.secs); print('problems.tsv:', [p for p in problems(log) if p[0] != 'same_disk']); print('errors.tsv:', [e[1:] for e in errors(log) if e[1] != 'same_disk'])
b = get(dst + '/film.mov'); z = [i for i in range(0, len(film), 4096) if b[i:i + 4096] != film[i:i + 4096]]
print('unreadable on the source: 8.000-13.000 MiB; wrong (zeros) in the copy: %.3f-%.3f MiB (%d bytes)' % (z[0] / MB, (z[-1] + 4096) / MB, len(z) * 4096))
asked = [l for l in lines(W + '/fx.log')]; print('reads inside 13-16 MiB that were tried one by one: see trace'); print(asked[-6:])
