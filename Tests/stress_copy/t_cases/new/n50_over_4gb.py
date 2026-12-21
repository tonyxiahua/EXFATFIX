import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# A film of 4.6 GB (offsets beyond 32 bits): kill -9 beyond the 4 GiB border, a bad place beyond it, resume, compare.
W = newdir('n50'); src, dst, log = W + '/src', W + '/dst', W + '/log'; os.makedirs(src); size = 4_600_000_123
block = random.Random(50).randbytes(MB); h = hashlib.sha256(); t = time.time()
with open(src + '/film.mov', 'wb') as f:
    done = 0
    while done < size:
        b = (struct_pack(done) + block)[:MB][:size - done] if False else (done.to_bytes(8, 'little') + block[8:])[:size - done]; f.write(b); h.update(b); done += len(b)
os.utime(src + '/film.mov', (1_700_000_000, 1_700_000_000)); want = h.hexdigest(); print('film made in %.0f s' % (time.time() - t), flush=True); roots = dict(src=src, dst=dst, log=log)
p = start(copy_args(src, dst, log)); part = dst + '/film.mov.exfatdoctor_partial'; t = time.time()
def at():
    # how far the partial is: the rows of the record
    d = log + '/copy.partial'; n = 0
    for f in (os.listdir(d) if os.path.isdir(d) else []): n = max(n, sum(1 for l in lines(d + '/' + f) if l[:1].isdigit()))
    return n
while p.poll() is None and at() < 515: time.sleep(0.05)
p.kill(); r = finish(p, t, 10); print('killed after %.0f s with %d pieces on record (4 GiB = 512 pieces), exit %d' % (r.secs, at(), r.rc), flush=True)
bad = 4_500_000_768 // 4096 * 4096
r = run(copy_args(src, dst, log), env_for('op=pread,path=/src/film.mov,from=%d,to=%d,err=5' % (bad, bad + 4096), None, roots), timeout=900); print('second run, 4 KiB at %d unreadable: %s %.0f s' % (bad, brief(r), r.secs), [x for x in problems(log) if x[0] != 'same_disk'], [m[:120] for m in r.logs()][1:4], flush=True)
zero = []; pos = 0
with open(src + '/film.mov', 'rb') as a, open(dst + '/film.mov', 'rb') as b:
    while True:
        x, y = a.read(MB), b.read(MB)
        if not x and not y: break
        if x != y: zero += [(pos + i, y[i:i + 4096] == bytes(4096)) for i in range(0, len(x), 4096) if x[i:i + 4096] != y[i:i + 4096]]
        pos += MB
print('differences to the source (offset, zeros?):', zero[:5], 'of', len(zero)); r = run(copy_args(src, dst, log), timeout=900); print('third run, everything readable: %s %.0f s' % (brief(r), r.secs), 'identical:', sha(dst + '/film.mov') == want, '| in the folder:', sorted(tree(dst)))
