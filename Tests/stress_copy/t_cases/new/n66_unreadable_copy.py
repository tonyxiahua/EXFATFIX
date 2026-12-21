import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# The disk with the copy has a bad spot: one file in the copy can no longer be read (every read gives an error, until the disk is fine again).
# It must not be taken for the person's work or for a good copy, nor be forgotten, nor keep the file of the source from being stored.
import shutil
def show(r, log): return 'rc=%s %s %s' % (r.rc, brief(r).split('=>')[-1][:150], [(p[0], p[1][:60], p[2]) for p in problems(log) if p[0] != 'same_disk'])
# (the fault library knows pread, which the app uses; the Python tools use read: there the file cannot be opened)
PY = 'PYTOOLS' in os.environ
BAD = lambda dst: 'op=open,root=dst,exact=%s/d/film.mov,err=5' % dst if PY else 'op=pread,root=dst,path=film,err=5'
def scene(name, prepare, hole=None, gone=False):
    W = newdir('n66', SCR + '/new'); R = random.Random(66); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log); bad = []
    one = R.randbytes(90_000); put(src, 'd/film.mov', one, 1_700_000_000); put(src, 'd/other.mov', R.randbytes(5000), 1_700_000_000); time.sleep(2.1)
    r = run(copy_args(src, dst, log), env_for(hole, None, roots, log=W + '/fx0.log')); print('== %s\n   first run            %s' % (name, show(r, log)))
    dst = prepare(W, src, dst, log) or dst; roots = dict(src=src, dst=dst, log=log); time.sleep(2.1)
    f = BAD(dst)
    r = run(['verify', dst, '--log', log, '--fresh'], env_for(f, None, roots, log=W + '/fx1.log')); print('   check, unreadable    rc=%s %s' % (r.rc, {k: v for k, v in (r.last('verified') or {}).items() if k in VK and v} if hasattr(r, 'last') else ''))
    if r.rc == 0: bad.append('a check of an unreadable copy says all is well')
    for k in (1, 2):
        r = run(copy_args(src, dst, log), env_for(f, None, roots, log=W + '/fx2.log')); print('   run %d, unreadable    %s' % (k, show(r, log)))
        named = [p for p in problems(log) if 'film' in p[2] and p[0][0].isupper()]
        c = {sha(p) for p in [os.path.join(a, n) for a, _, ns in os.walk(dst) for n in ns]}; names = sorted(n for n in os.listdir(dst + '/d'))
        if not gone and not named and not [n for n in names if 'film' in n and n != 'film.mov'] and r.rc == 0: bad.append('run %d says all is well' % k)
        print('                        in the copy:', names)
    r = run(copy_args(src, dst, log), env_for(None, None, roots)); print('   run 3, readable again %s' % show(r, log)); names = sorted(os.listdir(dst + '/d'))
    v = run(['verify', dst, '--log', log, '--fresh'], env_for(None, None, roots)); print('   check, readable again rc=%s | %s' % (v.rc, names))
    if not gone and get(dst + '/d/film.mov') != one: bad.append('the file under the name is not the one of the source')
    if not any(sha(dst + '/d/' + n) == hashlib.sha256(one).hexdigest() for n in names): bad.append('the content is nowhere')
    if v.rc != 0: bad.append('the last check is not clean')
    g = [x for x in verified(log)]
    if not any(sha(os.path.join(dst, x[3])) == hashlib.sha256(one).hexdigest() for x in g if os.path.isfile(os.path.join(dst, x[3])) and x[0] == 'OK'): bad.append('no check looks at it')
    print('   ', 'WRONG: ' + '; '.join(bad) if bad else 'RIGHT'); sys.stdout.flush(); return not bad
def touched(W, src, dst, log): os.utime(dst + '/d/film.mov', (1_700_500_000, 1_700_500_000))
def moved(W, src, dst, log):
    subprocess.run(['cp', '-Rp', dst, W + '/dst2'], check=True); os.rename(src + '/d/film.mov', W + '/away'); return W + '/dst2'
def nothing(W, src, dst, log): pass
def gone(W, src, dst, log): os.rename(src + '/d/film.mov', W + '/away')
ok = [scene('the date of the copy has changed', touched), scene('another folder, and the source has the file no more', moved, gone=True), scene('an incomplete copy', nothing, 'op=pread,root=src,path=film.mov,from=50000,to=50001,err=5'),
      scene('a good copy', nothing), scene('a good copy, and the source has the file no more', gone, gone=True)]
print('%d of %d right' % (sum(ok), len(ok)))
