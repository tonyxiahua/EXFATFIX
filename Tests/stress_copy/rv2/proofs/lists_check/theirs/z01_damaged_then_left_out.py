# a file in the source's trash (or in a cache folder) has a spot that cannot be read: DAMAGED; the person then chooses not to copy the trash (--no-trash), with and without taking it out of the copy
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('z01', SCR)
for where, opt, inside in (('.Trashes/501/old.mov', ['--no-trash'], '原盘废纸篓里的文件'), ('cache/old.mov', ['--skip', 'cache'], 'cache')):
    for taken_out in (False, True):
        w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'; put(s, 'film/a.mov', b'a' * 3000); put(s, where, os.urandom(300000))
        e = env_for('op=pread,path=/src/%s,from=65536,to=81920,err=5' % where, None, dict(src=s, dst=t, log=l))
        def go(more): return run(copy_args(s, t, l, True, more), env=e)
        def ps(): return [(a, b[:60], c) for a, b, c in probs(l) if a != 'same_disk']
        r = go([]); print('%s: run 1 %s %s' % (where, brief(r)[:150], ps()))
        if taken_out: os.rename(t + '/' + inside, w + '/taken out')
        for k in (2, 3): r = go(opt); print('   run %d %s%s: %s %s' % (k, ' '.join(opt), ', taken out of the copy' if taken_out else '', brief(r)[:170], ps()))
        print('   verify alone rc', check(t, l).rc, '| a new place, left out from the start: rc', run(copy_args(s, w + '/dst2', w + '/log2', True, opt), env=env_for(None, None, dict(src=s))).rc)
print(d)
