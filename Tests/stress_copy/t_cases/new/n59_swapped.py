import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# A complete copy must not make room for something that nobody has checked, or that is not what was looked at.
# A: between the look at the file and its opening another file, as large and as old, takes its place (the older, shorter version was copied before).
# B: two files change names with each other, and the disk with the copy writes one bit of a new copy wrong: the older copies have to be there still.
import threading
T = 1_700_000_000
def dated(p, t): os.utime(p, (t, t))
def whole(dst): return {sha(dst + '/' + f): f for f in tree(dst) if os.path.isfile(dst + '/' + f) and not os.path.islink(dst + '/' + f)}
for size in (3000, 40 << 20):
    W = newdir('n59', SCR + '/new'); R = random.Random(59); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
    put(src, 'R/a.mov', R.randbytes(size - 100)); dated(src + '/R/a.mov', T); time.sleep(1.2); old = sha(src + '/R/a.mov')
    r = run(copy_args(src, dst, log), env_for(None, None, roots)); print('A %d bytes: run 1' % size, brief(r))
    with open(src + '/R/a.mov', 'ab') as f: f.write(R.randbytes(100))
    dated(src + '/R/a.mov', T + 60); grown = sha(src + '/R/a.mov'); put(W, 'other.mov', R.randbytes(size), T + 60); other = sha(W + '/other.mov')
    def later():
        time.sleep(1.5); os.rename(src + '/R/a.mov', W + '/grown.mov'); os.rename(W + '/other.mov', src + '/R/a.mov')
    th = threading.Thread(target=later); t0 = time.time(); th.start()
    r = run(copy_args(src, dst, log), env_for('op=open,path=/src/R/a.mov,err=0,delay=3000,count=1', None, roots)); th.join()
    have = whole(dst); print('   run 2, replaced at its opening:', brief(r), '%.0f s' % (time.time() - t0), [p for p in problems(log) if p[0] != 'same_disk'])
    print('   the older copy:', have.get(old, 'LOST'), '| the one that is on the source now:', have.get(other, 'NOT COPIED'), '| the one that went away:', have.get(grown, 'not copied (right)'))
W = newdir('n59', SCR + '/new'); R = random.Random(60); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log)
put(src, 'a.mov', R.randbytes(5000)); put(src, 'b.mov', R.randbytes(7000)); dated(src + '/a.mov', T); dated(src + '/b.mov', T + 60); time.sleep(1.2)
a, b = sha(src + '/a.mov'), sha(src + '/b.mov')
r = run(copy_args(src, dst, log), env_for(None, None, roots)); print('B: run 1', brief(r))
os.rename(src + '/a.mov', src + '/x'); os.rename(src + '/b.mov', src + '/a.mov'); os.rename(src + '/x', src + '/b.mov')
for skip in range(4):
    D = W + '/dst%d' % skip; L = W + '/log%d' % skip; shutil.copytree(dst, D); shutil.copytree(log, L)
    for f in ('a.mov', 'b.mov'): shutil.copystat(dst + '/' + f, D + '/' + f)
    r = run(copy_args(src, D, L), env_for('op=pwrite,path=/dst%d/,skip=%d,count=1,flip=1' % (skip, skip), None, dict(src=src, dst=D, log=L)))
    have = whole(D); print('   names changed, write %d wrong by one bit:' % skip, brief(r), '|', 'a:', have.get(a, 'LOST'), '| b:', have.get(b, 'LOST'))
