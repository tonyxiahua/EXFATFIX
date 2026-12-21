import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# The tags, the comment or another attribute cannot be written to the copy: a few times in a row, or not at all in this run.  The reason is to be
# said for as long as they are missing, they are to arrive as soon as it works again, and what the person has given to a copy stays.
import plistlib
TAGS, NOTE, OWN = 'com.apple.metadata:_kMDItemUserTags', 'com.apple.metadata:kMDItemFinderComment', 'user.camera'
def give(p, n, v): subprocess.run(['xattr', '-w', '-x', n, v.hex(), p], check=True)
def have(p):
    r = {}
    for n in (TAGS, NOTE, OWN):
        x = subprocess.run(['xattr', '-p', '-x', n, p], capture_output=True, text=True)
        if x.returncode == 0: r[n] = bytes.fromhex(''.join(x.stdout.split()))
    return r
pl = lambda o: plistlib.dumps(o, fmt=plistlib.FMT_BINARY)
for what, fx in [('1 time', 'count=1'), ('2 times', 'count=2'), ('4 times', 'count=4'), ('5 times', 'count=5'), ('9 times', 'count=9'), ('16 times', 'count=16'), ('always', 'count=-1')]:
    for err in (13, 5, 1):
        W = newdir('n61', SCR + '/new'); R = random.Random(61); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log); bad = []
        for f, n in (('a.mov', 5000), ('d/b.mov', 300000), ('d/c.mov', 10)): put(src, f, R.randbytes(n))
        give(src + '/a.mov', TAGS, pl(['红色\n6'])); give(src + '/d/b.mov', TAGS, pl(['好\n2', '蓝色\n4'])); give(src + '/d/b.mov', NOTE, pl('第一条')); give(src + '/d/c.mov', OWN, b'A7')
        give(src + '/d', TAGS, pl(['绿色\n2']))
        time.sleep(2.2)
        r1 = run(copy_args(src, dst, log), env_for('op=setxattr,root=dst,%s,err=%d' % (fx, err), None, roots, log=W + '/fx1.log'))
        kinds = {}
        for p in problems(log): kinds.setdefault(p[2], []).append(p[0])
        for f in ('a.mov', 'd/b.mov', 'd/c.mov', 'd'):
            w, h = have(src + '/' + f), have(dst + '/' + f)
            if h != w and not {'xattr', 'FAILED_XATTR'} & set(kinds.get(f, [])): bad.append('run 1: %s lacks %s, and it says %s' % (f, [n.split(':')[-1] for n in w if h.get(n) != w[n]], kinds.get(f)))
            if 'marks_differ' in kinds.get(f, []): bad.append('run 1: %s: taken for the person\'s doing' % f)
        r2 = run(copy_args(src, dst, log), env_for(None, None, roots))
        for f in ('a.mov', 'd/b.mov', 'd/c.mov', 'd'):
            if have(src + '/' + f) != have(dst + '/' + f): bad.append('run 2: %s still lacks something' % f)
        if r1.rc not in (0, 1) or r2.rc != 0: bad.append('codes %d %d' % (r1.rc, r2.rc))
        p2 = [p for p in problems(log) if p[0] != 'same_disk']
        if p2: bad.append('run 2 says %s' % p2)
        # now the person takes the tags of one copy away and gives others to another one: that stays
        subprocess.run(['xattr', '-d', TAGS, dst + '/a.mov'], capture_output=True); give(dst + '/d/b.mov', TAGS, pl(['紫色\n3']))
        r3 = run(copy_args(src, dst, log), env_for(None, None, roots))
        if have(dst + '/a.mov') or have(dst + '/d/b.mov') != {TAGS: pl(['紫色\n3']), NOTE: pl('第一条')}: bad.append('run 3: the person\'s tags did not stay: %s %s' % (have(dst + '/a.mov'), have(dst + '/d/b.mov')))
        print('%s, errno %d: %s | %s | %s' % (what, err, brief(r1)[:110], {k: v for k, v in kinds.items()}, 'RIGHT' if not bad else 'WRONG: ' + '; '.join(bad)))
