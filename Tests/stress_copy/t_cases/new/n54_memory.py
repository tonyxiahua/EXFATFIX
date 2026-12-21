#!/usr/bin/python3 -I
"""n54_memory.py BINARY WORKDIR: files that another program keeps in memory can only be checked from there: is that said, and are they
read again at the next check?  Then: many of them (as if the disk were always like that), errors in Chinese, --while PID."""
import os as _os_env; _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import os, sys, subprocess, json, time, signal, glob
EXE, W = sys.argv[1:3]; INC = (_EXFAT_TEST_SCRATCH + '/inc/inc')
os.makedirs(W); bad = 0
def ok(what, right, more=''):
    global bad; bad += not right; print('%s %s %s' % ('ok   ' if right else 'WRONG', what, more if not right or len(str(more)) < 120 else ''))
def run(*a, **k): return subprocess.run([EXE] + list(a), capture_output=True, text=True, timeout=120, **k)
def mk(n, sizes):
    s = '%s/%s_src' % (W, n); os.makedirs(s)
    for i, z in enumerate(sizes): open('%s/f%02d.bin' % (s, i), 'wb').write(os.urandom(z))
    time.sleep(2.2)          # (a file made this very second is read once more at the next run, on HFS+)
    return s, '%s/%s_dst' % (W, n), '%s/%s_log' % (W, n)
def lines(log, n=None): return [l.split('\t') for l in open(glob.glob(log + '/*.verified.tsv')[0]).read().split('\n') if l and not l.startswith('status')]
def hold(fs): ps = [subprocess.Popen([INC, f, 'hold', '600'], stdout=subprocess.DEVNULL) for f in fs]; time.sleep(1.5); return ps
# 1 one file of four
s, d, log = mk('one', [300000, 5 << 20, 70000, 40 << 20]); r = run('copy', s, d, '--log', log, '--no-trash'); ok('copied', r.returncode == 0, r.stderr[-300:])
time.sleep(2.2); ps = hold([d + '/f01.bin']); r = run('copy', s, d, '--log', log, '--no-trash', '--verify'); t = r.stdout + r.stderr
ok('says that one may come from memory', r.returncode == 0 and '其中 1 个文件' in t, t[-400:]); ok('marked in the list', [l[5].startswith('m') for l in sorted(lines(log), key=lambda l: l[3])] == [False, True, False, False], lines(log))
r = run('copy', s, d, '--log', log, '--no-trash', '--verify'); t = r.stdout + r.stderr; ok('still held: read again, said again', '其中 1 个文件' in t and len(lines(log)) == 5, (t[-300:], len(lines(log))))
for p in ps: p.kill()
time.sleep(.5); r = run('copy', s, d, '--log', log, '--no-trash', '--verify'); t = r.stdout + r.stderr
ok('let go: read from the disk, no word any more', '其中' not in t and len(lines(log)) == 6 and not lines(log)[-1][5].startswith('m'), (t[-300:], lines(log)[-1]))
r = run('copy', s, d, '--log', log, '--no-trash', '--verify'); ok('after that nothing is read again', len(lines(log)) == 6, len(lines(log)))
# 2 most of them
s, d, log = mk('many', [40000] * 30); run('copy', s, d, '--log', log, '--no-trash'); time.sleep(2.2); ps = hold(['%s/f%02d.bin' % (d, i) for i in range(25)])
r = run('copy', s, d, '--log', log, '--no-trash', '--verify'); t = r.stdout + r.stderr; ok('25 of 30 said', '其中 25 个文件' in t, t[-300:]); n = len(lines(log))
r = run('copy', s, d, '--log', log, '--no-trash', '--verify'); t = r.stdout + r.stderr; ok('not read again for nothing, but said again', len(lines(log)) == n and '其中 25 个文件' in t, (n, len(lines(log)), t[-300:]))
for p in ps: p.kill()
# 3 errors in Chinese
for what, a in (('log', ['copy', s, W + '/x1', '--log', '/private/var/db/nothere/x']), ('dest', ['copy', s, '/private/var/db/nothere/x', '--log', W + '/x2log']), ('verify', ['verify', d, '--log', '/private/var/db/nothere/y'])):
    r = run(*a); t = (r.stdout + r.stderr).strip(); ok('%s: rc 2, in Chinese' % what, r.returncode == 2 and 'permission' not in t.lower() and 'You ' not in t, t[-200:])
# 4 --while
p = subprocess.Popen(['/bin/sleep', '3']); img = W + '/no.img'
r = run('check', '/dev/null', '--while', 'abc'); ok('--while wants a number', r.returncode == 2 and '--while' in r.stderr, r.stderr[-100:])
p.kill(); p.wait(); print('%d wrong' % bad); sys.exit(bad > 0)
