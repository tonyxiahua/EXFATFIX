import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# People go on working with the disk after the first copy, and they tidy up the copy too.
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
def wrongs(log): last = {v[3]: v[0] for v in verified(log)}; return {k: s for k, s in sorted(last.items()) if s not in ('OK', 'CHANGED', 'DAMAGED', 'GONE')}
def world(base):
    W = newdir('r23', base); R = random.Random(23); src, dst, log = W + '/src', W + '/dst', W + '/log'
    for i in range(3): put(src, 'Day 1/clip%d.mov' % i, R.randbytes(3000)); put(src, 'Day 2/clip%d.mov' % i, R.randbytes(3000))
    put(src, 'notes.txt', b'line\n' * 100); return W, src, dst, log
def show(n, src, dst, log, v=True):
    r = run(copy_args(src, dst, log)); print('   copy %d: %s\n       problems.tsv %s, found by the check: %s\n       in the copy is everything that is on the source: %s' % (n, brief(r), P(log), wrongs(log), compare(src, dst) == []))
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    print('=====', fs); print('--- A: a folder got a better name on the source; the next copy has it twice, so the person deletes the one with the old name in the copy')
    W, src, dst, log = world(base); show(1, src, dst, log); os.rename(src + '/Day 1', src + '/Day 1 Hamburg'); show(2, src, dst, log); print('     in the copy:', sorted(os.listdir(dst))); os.rename(dst + '/Day 1', W + '/Trash of the person'); print('     in the copy:', sorted(os.listdir(dst)))
    for n in (3, 4, 5): show(n, src, dst, log)
    r = run(['verify', dst, '--log', log]); print('   verify: rc=%d %s' % (r.rc, r.out.strip().replace('\n', ' | ')))
    print('--- B: a bad take is deleted on the source and in the copy'); W, src, dst, log = world(base); show(1, src, dst, log); os.rename(src + '/Day 2/clip1.mov', W + '/t1'); os.rename(dst + '/Day 2/clip1.mov', W + '/t2')
    for n in (2, 3): show(n, src, dst, log)
    print('--- C: notes.txt is kept in the copy only from now on (deleted on the source), and some lines in it are deleted'); W, src, dst, log = world(base); show(1, src, dst, log); os.rename(src + '/notes.txt', W + '/t1'); open(dst + '/notes.txt', 'wb').write(b'line\n' * 60); time.sleep(0.2)
    for n in (2, 3): show(n, src, dst, log)
