import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# The disk of the copy does not give the tags of a copy at one moment (each getxattr on the copy in turn: once, twice, or every one from there on).
# That is not the same as "there are none": the tag of the source has to be on the new copy, a tag that the person has given to the copy has to be
# somewhere (on the new copy, or on the old one under its other name), and what is missing is said for as long as it is so.
import plistlib
TAGS, NOTE = 'com.apple.metadata:_kMDItemUserTags', 'com.apple.metadata:kMDItemFinderComment'
pl = lambda o: plistlib.dumps(o, fmt=plistlib.FMT_BINARY)
RED, MINE, TEXT, TEXT2 = pl(['红色\n6']), pl(['我的\n3']), pl('第一条'), pl('第二条')
def give(p, n, v): subprocess.run(['xattr', '-w', '-x', n, v.hex(), p], check=True)
def take(p, n): subprocess.run(['xattr', '-d', n, p], check=True)
def have(p):
    r = {}
    for n in (TAGS, NOTE):
        x = subprocess.run(['xattr', '-p', '-x', n, p], capture_output=True, text=True)
        if x.returncode == 0: r[n] = bytes.fromhex(''.join(x.stdout.split()))
    return r
WHOSE = {'the tag of the source': lambda p: None, 'another tag, given by the person': lambda p: give(p, TAGS, MINE), 'no tag: the person took it away': lambda p: take(p, TAGS)}
ONLY = sys.argv[1:]
total = wrong = 0
for what in ('a newer version', 'damaged, now readable', 'another comment on the source', 'a folder'):
    if ONLY and what.split()[1 if what.startswith('a ') else 0] not in ONLY: continue      # newer damaged, another folder
    for whose, do in [x for x in WHOSE.items() if x[0].startswith('no tag')]:
        for count in [2] * 40:
            skip = 0; fired = 0; bads = []
            while True:
                W = newdir('n63', SCR + '/new'); R = random.Random(63); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log); bad = []
                one, two = R.randbytes(9000), R.randbytes(12000); put(src, 'd/film.mov', one, 1_700_000_000); it = 'd' if what == 'a folder' else 'd/film.mov'
                give(src + '/' + it, TAGS, RED); give(src + '/' + it, NOTE, TEXT); os.utime(src + '/d', (1_700_000_000, 1_700_000_000))
                hole = 'op=pread,root=src,path=film.mov,from=5000,to=5001,err=5' if what.startswith('damaged') else None
                r1 = run(copy_args(src, dst, log), env_for(hole, None, roots, log=W + '/fx1.log'))
                if have(dst + '/' + it) != {TAGS: RED, NOTE: TEXT}: bad.append('run 1: the copy has %s' % have(dst + '/' + it))
                do(dst + '/' + it)
                if what == 'a newer version': put(src, 'd/film.mov', two, 1_700_009_000); one = two
                if what.startswith('another'): give(src + '/' + it, NOTE, TEXT2)
                note = TEXT2 if what.startswith('another') else TEXT
                fx = 'op=getxattr,root=dst,skip=%d,count=%d,err=5' % (skip, count)
                r2 = run(copy_args(src, dst, log), env_for(fx, None, roots, log=W + '/fx2.log'))
                f = sum('FIRED' in l for l in open(W + '/fx2.log', errors='replace')) if os.path.exists(W + '/fx2.log') else 0
                p2 = [p[0] for p in problems(log) if p[0] != 'same_disk']
                r3 = run(copy_args(src, dst, log), env_for(None, None, roots)); p3 = [p for p in problems(log) if p[0] not in ('same_disk', 'marks_differ')]
                r4 = run(copy_args(src, dst, log), env_for(None, None, roots)); last = r4.last('copied')
                now = have(dst + '/' + it); olds = [have(dst + '/d/' + n) for n in os.listdir(dst + '/d') if '(' in n]
                if get(dst + '/d/film.mov') != one: bad.append('not the content of the source')
                if whose.startswith('the tag') and now != {TAGS: RED, NOTE: note}: bad.append('the copy lacks %s' % [n.split(':')[-1] for n, v in ((TAGS, RED), (NOTE, note)) if now.get(n) != v])
                if whose.startswith('another') and not any(h.get(TAGS) == MINE for h in [now] + olds): bad.append('the tag of the person is nowhere')
                if whose.startswith('no tag') and TAGS in now and not olds and what != 'a folder':      # (nobody writes down what a folder got: there it comes back)
                    bad.append('the tag that the person took away is back')
                if now.get(NOTE) != note: bad.append('the comment is not the one of the source')
                if r2.rc not in (0, 1) or r3.rc != 0 or r4.rc != 0 or p3: bad.append('codes %d %d %d %s' % (r2.rc, r3.rc, r4.rc, p3))
                if last.get('filesCopied') or (last.get('xattrSet') and what != 'a folder'):      # (a folder gets them at every run)
                    bad.append('run 4 still does something: %s %s' % (last.get('filesCopied'), last.get('xattrSet')))
                for i, r in ((1, r1), (2, r2), (3, r3), (4, r4)):
                    if r.rc not in (0, 1): print('RUN', i, r.rc, r.err[-900:], open(log + '/copy.log', errors='replace').read()[-900:] if os.path.exists(log + '/copy.log') else 'no log')
                if skip >= 1 or not f: break
                fired += 1; total += 1
                if bad: wrong += 1; bads.append('skip %d: %s (said: %s)' % (skip, '; '.join(sorted(set(bad))), p2))
                skip += 1
            print('%-30s | %-34s | %-5s | %2d places: %s' % (what, whose, {1: 'once', 2: 'twice', -1: 'always'}[count], fired, 'RIGHT' if not bads and not bad else 'WRONG ' + ' / '.join(bads + (['without a fault: ' + '; '.join(bad)] if bad else [])))); sys.stdout.flush()
print('%d faults, %d wrong' % (total, wrong))
