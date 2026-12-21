# lists of the Python tool as it was before December 11 (8 columns; rescue_copy.py.bak_v2), and of 1.2.1, both with a large file that had a bad spot, was stopped and gone on with: they say OK with a hole in it
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_WORK = _os_env.environ.get("EXFAT_WORK") or _os_env.sys.exit("set EXFAT_WORK first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
PY0 = (_EXFAT_WORK + '/tools/rescue_copy.py.bak_v2')
d = newdir('y01', BASE); A = os.urandom(MB) * 72
def report(what, s, t, l):
    for k in range(2):
        h = get(t + '/big.mov') == A if os.path.isfile(t + '/big.mov') else None
        r = new(s, t, l); v = check(t, l)
        print('   %s1.2.2: big.mov before %s, after %s | %s | verify alone %s | left %s' % ('again ' if k else '', h, get(t + '/big.mov') == A, brief(r)[:150], v.rc, [x for x in tree(t) if 'partial' in x or '旧' in x or '不一样' in x]))
        ps = [(a, b[:90], c) for a, b, c in probs(l) if a != 'same_disk']
        if ps: print('      ', ps)
# the oldest Python tool, plain: one part by it, the rest by 1.2.2
w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'; small_tree(s, n=12); r = py(PY0, s, t, l); print('py0 rc', r.rc, (r.err or '')[-200:], '| columns', len(open(l + '/copy.manifest.tsv', encoding='utf-8').readline().split('\t')))
put(s, 'film/new.mov', b'n' * 3000); r = new(s, t, l); print('   1.2.2:', brief(r), truth(s, t, l, r)); r = new(s, t, l); print('   again :', brief(r), truth(s, t, l, r))
# with a hole
for nm in ('py0', '1.2.1'):
    w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'; put(s, 'big.mov', A); put(s, 'small.txt', b'x')
    if nm == 'py0':
        p = subprocess.Popen(['/usr/bin/python3', '-I', PY0, s, t, l], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd='/', env=PLAIN); h = t + '/big.mov.rescue_partial'
        while p.poll() is None and not (os.path.exists(h) and os.path.getsize(h) > 40 * MB): time.sleep(0.002)
        p.kill(); p.wait(); print('py0 killed, half file', os.path.getsize(h) // MB if os.path.exists(h) else None, 'MB')
        if not os.path.exists(h): continue
        with open(h, 'r+b') as f: f.seek(5 * MB); f.write(b'\0' * 8192)        # what the old tool writes for a spot that cannot be read
        r = py(PY0, s, t, l); lg = open(l + '/copy.log').read()
    else:
        e = env_for('op=pread,path=/src/big.mov,skip=8,count=1,sig=9', None, dict(src=s, dst=t, log=l)); r1 = run(copy_args(s, t, l, verify=False), env=e, exe=OLD); h = [t + '/' + x for x in tree(t) if 'partial' in x][0]
        print('1.2.1 killed, half file', os.path.getsize(h) // MB, 'MB')
        with open(h, 'r+b') as f: f.seek(5 * MB); f.write(b'\0' * 8192)
        r = old(s, t, l); lg = open(l + '/copy.log').read()
    print('   %s went on: rc %s, content right: %s, list: %s, log: %s' % (nm, r.rc, get(t + '/big.mov') == A, [x.split('\t')[0] for x in open(l + '/copy.manifest.tsv').read().split('\n') if 'big.mov' in x], [x for x in lg.split('\n') if 'resuming' in x]))
    report(nm, s, t, l)
print(d)
