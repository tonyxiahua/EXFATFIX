# killed in the middle of a large file (40 MB), gone on with by 1.2.2, with and without a change of the source in between
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
only = [a for a in sys.argv[1:] if not a.startswith('-')]
d = newdir('q01', BASE)
A = os.urandom(MB) * 40; B = os.urandom(MB) * 40
def halves(t): return [(x, os.path.getsize(t + '/' + x) // MB) for x in tree(t) if 'partial' in x]
def kill_fx(exe): 
    def f(s, t, l):
        e = env_for('op=pread,path=/src/big.mov,skip=4,count=1,sig=9', None, dict(src=s, dst=t, log=l)); return run(copy_args(s, t, l, verify=False), env=e, exe=exe)
    return f
def kill_py(tool):
    def f(s, t, l):
        t0 = time.time(); p = subprocess.Popen(['/usr/bin/python3', '-I', tool, s, t, l, '--tag', 'copy'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd='/', env=PLAIN)
        while p.poll() is None and time.time() - t0 < 60:
            h = [x for x in (os.listdir(t) if os.path.exists(t) else []) if x.endswith('partial')]
            if h and os.path.getsize(t + '/' + h[0]) >= 16 * MB: break
            time.sleep(0.001)
        p.kill(); return finish(p, t0)
    return f
def c_none(s): pass
def c_newer(s): put(s, 'big.mov', B, mtime=1_700_500_000)
def c_gone(s): os.rename(s + '/big.mov', s + '/../big.away')
def c_renamed(s): os.rename(s + '/big.mov', s + '/big renamed.mov')
for mk, first in (('1.2.1', kill_fx(OLD)), ('1.2.2', kill_fx(EXE)), ('py1', kill_py(PY1)), ('py2', kill_py(PY2))):
    for cn, ch in (('unchanged', c_none), ('newer', c_newer), ('gone', c_gone), ('renamed', c_renamed)):
        if only and mk not in only and cn not in only: continue
        w = newdir('w_%s_%s' % (mk, cn), d); s, t, l = w + '/src', w + '/dst', w + '/log'
        put(s, 'big.mov', A); put(s, 'small.txt', b'x'); r1 = first(s, t, l)
        h1 = halves(t); ch(s)
        r = new(s, t, l); tr = truth(s, t, l, r); ps = [q for q in probs(l) if q[0] != 'same_disk']; v = check(t, l)
        r3 = new(s, t, l); p3 = [q for q in probs(l) if q[0] != 'same_disk']
        print('%-6s %-10s killed rc %s, half: %s' % (mk, cn, r1.rc, h1)); print('        1.2.2: %s' % brief(r)[:230])
        if tr: print('        COMPLAINT', str(tr)[:300])
        if ps: print('        problems', [(a, b[:100], c) for a, b, c in ps[:4]])
        print('        half files left in the copy: %s; verify alone rc %s; again rc %s %s' % (halves(t), v.rc, r3.rc, [(a, b[:60], c) for a, b, c in p3[:3]]), flush=True)
# 1.2.1 killed, source changed, 1.2.1 went on (mixes two versions without noticing), then 1.2.2
w = newdir('w_mixed', d); s, t, l = w + '/src', w + '/dst', w + '/log'; put(s, 'big.mov', A); put(s, 'small.txt', b'x')
r1 = kill_fx(OLD)(s, t, l); c_newer(s); r2 = old(s, t, l); print('1.2.1 killed, newer version, 1.2.1 again: rc', r2.rc, 'right' if get(t + '/big.mov') == B else 'A MIX OF BOTH', [m for m in r2.logs() if 'resuming' in m])
r = new(s, t, l); print('   1.2.2:', brief(r)[:200], 'right' if get(t + '/big.mov') == B else 'STILL WRONG', [(a, b[:80], c) for a, b, c in probs(l) if a != 'same_disk'])
print(d)
