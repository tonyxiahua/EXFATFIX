import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# A film of 90 MB of which only the first 8 MB can be read.  The design: after 64 MiB in a row without one readable byte the file is given up (FAILED_READ).
W = newdir('r38'); R = random.Random(38); src, dst, log = W + '/src', W + '/dst', W + '/log'
put(src, 'film.mov', R.randbytes(90 * MB)); put(src, 'ok.txt', b'fine')
r = run(copy_args(src, dst, log), env_for('op=pread,root=src,path=film.mov,from=%d,to=%d,err=5' % (8 * MB, 999 * MB), None, {'src': src}), timeout=3000)
print(brief(r), '%.0f s' % r.secs); print([x for x in problems(log) if x[0] != 'same_disk']); print([(f, os.lstat(dst + '/' + f).st_size) for f in tree(dst)]); print(time.strftime('%H:%M:%S'))
