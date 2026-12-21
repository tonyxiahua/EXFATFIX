# on top of c.py: building blocks of the "lists" tests
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/c.py')).read())
PLAIN = dict(os.environ)
for k in list(PLAIN):
    if k.startswith('FX') or k.startswith('DYLD'): del PLAIN[k]

def new(src, dst, log, verify=True, more=(), env=None, timeout=300, exe=None):
    return run(copy_args(src, dst, log, verify, more), env=env or PLAIN, exe=exe, timeout=timeout)

def old(src, dst, log, verify=True, more=(), env=None, timeout=300):
    return run(copy_args(src, dst, log, verify, more), env=env or PLAIN, exe=OLD, timeout=timeout)

def py(tool, src, dst, log, more=(), timeout=300, env=None):
    t0 = time.time()
    p = subprocess.Popen(['/usr/bin/python3', '-I', tool, src, dst, log] + list(more), stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd='/', env=env or PLAIN)
    return finish(p, t0, timeout)

def check(dst, log, more=(), json_=False, env=None):
    return run(['verify', dst, '--log', log] + (['--progress-json'] if json_ else []) + list(more), env=env or PLAIN)

def probs(log, tag='copy', cap=40):
    return [tuple(x) for x in problems(log, tag)][:cap]

def truth(src, dst, log, r, trash=True, tag='copy', skip=()):
    """What the run said against what is so.  Returns a list of complaints."""
    bad = compare(src, dst, trash=trash, skip=skip)
    ps = problems(log, tag)
    caps = [p for p in ps if p[0][:1].isupper()]
    out = []
    if r.hung: out.append('HUNG')
    if r.rc not in (0, 1, 2, 3): out.append('CRASH rc %s' % r.rc)
    if r.rc == 0 and bad: out.append(('SAID FINE BUT', bad[:6]))
    if r.rc == 0 and caps: out.append(('RC0 WITH CAPS', caps[:5]))
    if r.rc == 1 and not caps and not r.last('verified').get('problems') and not r.last('verified').get('damaged') and not r.last('verified').get('notCopied'): out.append('RC1 WITHOUT REASON')
    if r.rc == 1 and not bad: out.append(('FALSE ALARM', caps[:5], r.last('verified')))
    if r.rc == 1 and bad:
        named = {tsv_un(p[2]) for p in caps}
        for what, rel in bad:
            if not any(rel == n or rel.startswith(n + '/') for n in named): out.append(('NOT NAMED', what, rel))
    if r.rc == 2: out.append(('STOPPED', r.err.strip()[-300:], [m for m in r.logs() if 'FATAL' in m]))
    return out

def tsv_un(s):
    o, i = '', 0
    while i < len(s):
        if s[i] == '\\' and i + 1 < len(s):
            o += {'t': '\t', 'n': '\n', 'r': '\r', '\\': '\\'}.get(s[i + 1], '\\' + s[i + 1]); i += 2
        else: o += s[i]; i += 1
    return o

def extra(src, dst):
    """files in dst that src has not (by path)"""
    a = {(x if not x.startswith('.Trashes') else '原盘废纸篓里的文件' + x[8:]) for x in tree(src)}
    return [x for x in tree(dst) if x not in a]

def wr(p, b):
    assert p.startswith(BASE + '/') or p.startswith(SCR + '/'), p
    with open(p, 'wb') as f: f.write(b)

def cp(a, b):
    assert b.startswith(BASE + '/') or b.startswith(SCR + '/'), b
    shutil.copytree(a, b, symlinks=True)

def small_tree(root, n=40, seed=1, names=True):
    rnd = random.Random(seed)
    for i in range(n):
        put(root, 'DCIM/%03dCARD/IMG_%04d.JPG' % (100 + i // 10, i), bytes([rnd.randrange(256) for _ in range(rnd.randrange(1, 3000))]), mtime=1_700_000_000 + i * 60)
    if names:
        for k, nm in enumerate(['片段 一.mov', 'café/naïve é.txt', 'café 2/naïve.txt', 'tab\tname.txt', 'line\nend.txt', 'cr\rname.txt', 'back\\slash\\t.txt', '"quoted", and.txt', 'a,b;c.txt', "it's $HOME `x`.txt", ' leading and trailing ', 'emoji 🎬.mov', 'x' * 200 + '.txt', '=1+1.txt', '1e10', '007', 'TRUE']):
            put(root, 'names/' + nm, b'content of %d ' % k + nm.encode()[:20], mtime=1_690_000_000 + k)
    put(root, 'empty.txt', b'')
    os.makedirs(root + '/empty folder', exist_ok=True)
    if not os.path.lexists(root + '/link'): os.symlink('DCIM/100CARD', root + '/link')
