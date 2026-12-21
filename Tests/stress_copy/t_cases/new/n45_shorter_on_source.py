import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# The good copy of a film is there.  Then the film on the failing disk gets shorter - a repair (First Aid, chkdsk) cut it, its date is the same as before - or an older version is there.  The same copy command again.
P = lambda: [p for p in problems(log) if p[0] != 'same_disk']
for case, size, date in (('cut to a third, date unchanged', 100_000, 1_700_000_000), ('same length, content partly zeros, date unchanged', 300_000, 1_700_000_000), ('an OLDER version (date 2 years before) of another length', 50_000, 1_640_000_000), ('the date is now 1.1.1980 (broken entry), cut to a third', 100_000, 315_532_800)):
    W = newdir('n45', SCR + '/new'); R = random.Random(45); src, dst, log = W + '/src', W + '/dst', W + '/log'; film = R.randbytes(300_000); put(src, 'Reel/film.mov', film); put(src, 'Reel/b.mov', b'b' * 100)
    r = run(copy_args(src, dst, log)); print('---', case); print('   run 1:', brief(r))
    put(src, 'Reel/film.mov', (film[:100_000] + bytes(200_000))[:size], date)
    r = run(copy_args(src, dst, log)); print('   run 2:', brief(r), P(), 'result.json', result(log)); have = contents(dst); print('   the whole film of run 1 is in the copy as:', have.get(hashlib.sha256(film).hexdigest(), 'NOWHERE'), '| in the folder:', {f: os.stat(dst + '/' + f).st_size for f in sorted(tree(dst))}); print('   log:', [m[:120] for m in r.logs()][1:])
