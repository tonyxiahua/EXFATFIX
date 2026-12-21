import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# "verify" as a command of its own, when reading its lists goes wrong at one moment.  Copy of 3000 files, the last one is wrong.  Must never end with 0.
import concurrent.futures, re
W = newdir('n41', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'
for i in range(3000): put(src, 'D%02d/some longer name for a clip %04d.mov' % (i // 100, i), b'%d' % i * 20)
r = run(copy_args(src, dst, log, verify=False)); print(brief(r), 'manifest: %d bytes' % os.stat(log + '/copy.manifest.tsv').st_size); flip(dst + '/D29/some longer name for a clip 2999.mov', 5); roots = dict(src=src, dst=dst, log=log)
r = run(['verify', dst, '--log', log, '--progress-json'], env_for('', None, roots, W + '/t.log', trace=True)); C = [l for l in lines(W + '/t.log') if re.match(r'\s*[\d.]+ log ', l)]; print('without a fault: rc=%d ok %s mismatch %s; calls on the log folder: %d' % (r.rc, r.last('verified').get('ok'), r.last('verified').get('mismatch'), len(C))); print([c[:30].strip() + ' ... ' + c.split('/')[-1] for c in C if 'manifest' in c][:14]); print([c[:30].strip() + ' ... ' + c.split('/')[-1] for c in C if 'manifest' not in c][:14])
def one(j):
    k, fx = j; L = '%s/log%03d' % (W, k); shutil.copytree(log, L)
    for n in os.listdir(L):
        if 'verify' in n: os.rename(L + '/' + n, L + '/x_' + n)
    r = run(['verify', dst, '--log', L, '--progress-json'], env_for(fx, None, dict(roots, log=L), L + '/fx.log')); fired = any('FIRED' in l for l in lines(L + '/fx.log')); v = r.last('verified'); return fx, r.rc, v.get('ok'), v.get('mismatch'), v.get('missing'), fired, r.err.strip()[:120], L
J = [('op=*,root=log,path=manifest,nth=%d,%s,count=1' % (n, w)) for n in range(1, 26) for w in ('err=5', 'err=4', 'short=100', 'zero=1')]; res = {}
with concurrent.futures.ThreadPoolExecutor(8) as ex:
    for x in ex.map(one, enumerate(J)): res.setdefault((x[1], x[2], x[3], x[4], x[6][:60]), []).append(x[0] if x[5] else 'not fired')
for k, v in res.items(): print(k, len(v), [x for x in v if x != 'not fired'][:4])
