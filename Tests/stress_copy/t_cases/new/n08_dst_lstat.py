import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# C8: the destination holds a file of the person with the same name.  Looking at it fails once (lstat: EIO / EINTR / ETIMEDOUT / EACCES, as network shares give).
def scen(name, fx, exact_call):
    W = newdir('n08'); R = random.Random(8); src, dst, log = W + '/src', W + '/dst', W + '/log'
    put(src, 'Project/film.prproj', b'from the disk' * 1000); mine = b'my own work of two weeks' * 5000; put(dst, 'Project/film.prproj', mine, 1_760_000_000)
    roots = dict(src=src, dst=dst, log=log)
    r = run(copy_args(src, dst, log), env_for(fx, roots=roots, log=W + '/fx.log')); keep = [f for f in tree(dst) if get(dst + '/' + f) == mine]
    print('%-60s %s\n      the person\'s file is still there as: %s | in the folder: %s | problems.tsv: %s' % (name, brief(r), keep or 'NOWHERE', tree(dst), [x for x in problems(log) if x[0] != 'same_disk']))
    for l in lines(W + '/fx.log'):
        if 'FIRED' in l: print('      ', l[:200])
scen('no fault', 'op=lstat,path=/nothing,err=5', 0)
for e in (EIO, EINTR, ETIMEDOUT, EACCES): scen('lstat of the file in the way fails once with %s' % os.strerror(e), 'op=lstat,ends=/dst/Project/film.prproj,err=%d,count=1' % e, 1)
