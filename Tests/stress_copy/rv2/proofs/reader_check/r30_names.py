import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# names that look like the copier's own ones, and the longest names there are
def tr(p):
    try: open(p, 'wb').write(b'x'); return True
    except OSError as e: return e.errno
for sb, db, what in ((SCR, SCR, 'APFS -> APFS'), (None, None, 'HFS+ -> HFS+'), (None, SCR, 'HFS+ -> APFS'), (SCR, None, 'APFS -> HFS+')):
    W = newdir('r30', sb); V = newdir('r30', db); R = random.Random(30); src, dst, log = W + '/src', V + '/dst', V + '/log'
    put(src, 'big.mov', R.randbytes(33 * MB)); put(src, 'big.mov.exfatdoctor_partial', R.randbytes(34 * MB)); put(src, 'b.txt', b'one'); put(src, 'b.txt.exfatdoctor_partial', b'two!')
    put(src, 'c (原来就在这里的 1).txt', b'three'); put(src, 'c.txt', b'four'); put(src, '原盘废纸篓里的文件/501/x.txt', b'my own'); put(src, '.Trashes/501/x.txt', b'in the trash')
    n = []
    for ch, k in (('a', 251), ('a', 255), ('文', 85), ('文', 251), ('文', 255), ('é', 127), ('😀', 63), ('😀', 127)):
        name = ch * k if k in (255, 85, 127, 63) else ch * k + '.txt'
        if ch == 'a' and k == 255: name = 'b' * 251 + '.mov'
        if len(name) > 255: name = name[:255]
        os.makedirs(src + '/long', exist_ok=True); ok = tr(src + '/long/' + name); n.append('%s*%d:%s' % (ch, k, 'yes' if ok is True else ok))
    print(what, ' names the source takes:', ' '.join(n))
    for i in (1, 2, 3):
        r = run(copy_args(src, dst, log), timeout=200); print('   copy %d: %s\n       differences %s\n       problems %s' % (i, brief(r), [(a, b[:40]) for a, b in compare(src, dst)], [(x[0], x[1][:60], x[2][:30]) for x in problems(log) if x[0] != 'same_disk']))
    print('   left:', [f[-60:] for f in tree(dst) if 'partial' in f or '原来' in f][:8])
