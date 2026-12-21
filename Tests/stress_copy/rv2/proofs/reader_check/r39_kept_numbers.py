import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# What happens to a file that is put back on the source and is the same (a control for the cure of r27: a new number alone must not give an alarm), and
# the good film that is put back when the list says DAMAGED (the disk said so then): is that one taken?
LIB = BASE + '/lib/libfx2.dylib'
for size, what in ((1 << 20, 'small'), (34 * MB, 'large')):
    W = newdir('r39', SCR if size < MB * 2 else None); R = random.Random(39); src, dst, log = W + '/disk', W + '/copy', W + '/log'; good = R.randbytes(size); other = put(W, 'another backup/A001.mov', good); p = src + '/A001.mov'
    os.makedirs(src); subprocess.run(['/usr/bin/ditto', other, p], check=True)
    a = run(copy_args(src, dst, log), env_for('op=pread,root=src,path=A001.mov,from=400000,to=410000,err=5', None, {'src': src}))
    print('%s: copy 1, with a bad spot: %s %s' % (what, brief(a), [x for x in problems(log) if x[0] != 'same_disk']))
    os.rename(p, W + '/in the Trash'); subprocess.run(['/usr/bin/ditto', other, p], check=True)
    for n in (2, 3): r = run(copy_args(src, dst, log)); print('   the good one was put back, copy %d: %s %s; the copy is the good one: %s' % (n, brief(r), [x for x in problems(log) if x[0] != 'same_disk'], get(dst + '/A001.mov') == good))
