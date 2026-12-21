import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# A file is copied whole.  Later it gets a tag, a comment, is hidden, locked, gets other permissions - and by then it cannot be read to its end
# any more (or not at all, or from a certain place on).  The good copy stays, and what was given to the file later comes along.
# At the run after that there is nothing to do, and what the person has given to the copy stays as well.
import plistlib
TAGS, NOTE = 'com.apple.metadata:_kMDItemUserTags', 'com.apple.metadata:kMDItemFinderComment'
def give(p, n, v): subprocess.run(['xattr', '-w', '-x', n, v.hex(), p], check=True)
def have(p):
    r = {}
    for n in (TAGS, NOTE):
        x = subprocess.run(['xattr', '-p', '-x', n, p], capture_output=True, text=True)
        if x.returncode == 0: r[n] = bytes.fromhex(''.join(x.stdout.split()))
    st = os.lstat(p); r['mode'] = oct(st.st_mode & 0o777); r['flags'] = st.st_flags & (stat.UF_HIDDEN | stat.UF_IMMUTABLE); r['mtime'] = int(st.st_mtime)
    return r
pl = lambda o: plistlib.dumps(o, fmt=plistlib.FMT_BINARY)
LATER = {'a tag': lambda p: give(p, TAGS, pl(['红色\n6'])), 'a comment': lambda p: give(p, NOTE, pl('后来写的')), 'hidden': lambda p: os.chflags(p, stat.UF_HIDDEN),
         'locked': lambda p: os.chflags(p, stat.UF_IMMUTABLE), 'permissions': lambda p: os.chmod(p, 0o600)}
for size, where in ((300_000, (100_000, 104_096)), (40 * MB, (17 * MB, 17 * MB + 4096)), (5000, (4500, 4600)), (200, (150, 160))):      # (read in pieces of 4 KiB: of the last one, nothing)
    for what, do in LATER.items():
        if size == 200 and what not in ('a tag', 'hidden'): continue
        W = newdir('n62', SCR + '/new'); R = random.Random(62); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log); bad = []
        film = R.randbytes(size); put(src, 'film.mov', film, 1_700_000_000); put(src, 'ok.txt', b'fine')
        time.sleep(2.2); r1 = run(copy_args(src, dst, log), env_for(None, None, roots))
        if r1.rc != 0: bad.append('run 1: code %d' % r1.rc)
        time.sleep(1.2); do(src + '/film.mov'); time.sleep(2.2)
        fx = 'op=pread,root=src,path=film.mov,from=%d,to=%d,err=5' % where
        r2 = run(copy_args(src, dst, log), env_for(fx, None, roots, log=W + '/fx2.log')); p2 = [p for p in problems(log) if p[0] != 'same_disk']; whole = size > 4096
        if get(dst + '/film.mov') != film: bad.append('run 2: the good copy is not there any more')
        if have(src + '/film.mov') != have(dst + '/film.mov') and r2.rc == 0: bad.append('run 2: says all is well, but the copy lacks it: %s' % {k: v for k, v in have(src + '/film.mov').items() if have(dst + '/film.mov').get(k) != v})
        if whole and r2.rc != 0: bad.append('run 2: code %d %s' % (r2.rc, p2))
        r3 = run(copy_args(src, dst, log), env_for(fx, None, roots, log=W + '/fx3.log')); c3 = r3.last('copied')
        if whole and (r3.rc != 0 or c3.get('filesCopied')): bad.append('run 3: code %d, copied %s' % (r3.rc, c3.get('filesCopied')))
        r4 = run(copy_args(src, dst, log), env_for(None, None, roots)); p4 = [p for p in problems(log) if p[0] != 'same_disk']
        if r4.rc != 0 or p4 or get(dst + '/film.mov') != film or have(src + '/film.mov') != have(dst + '/film.mov'): bad.append('run 4 (the disk is fine again): code %d %s' % (r4.rc, p4))
        left = [q for q in items(dst) if 'partial' in q or '(' in q]
        if left: bad.append('left over: %s' % left)
        for d in (src, dst):
            os.chflags(d + '/film.mov', 0); os.truncate(d + '/film.mov', 0)
        print('%9d bytes, %-12s %s %s %s %s | %s' % (size, what, r1.rc, r2.rc, r3.rc, r4.rc, 'RIGHT' if not bad else 'WRONG: ' + '; '.join(bad))); sys.stdout.flush()
