import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# A file was copied, and then the source has a folder of the same name: its copy is kept under another name and it is the only one left.  A check has to
# look at it for as long as it lies there, also when that folder is empty, or could not be read once; and once the person has deleted it, nobody asks for it any more.
W = newdir('n65', SCR + '/new'); wrong = 0; R = random.Random(65); D = 1_700_000_000
def say(ok, what, *more):
    global wrong
    wrong += not ok; print('   %s %-58s %s' % ('RIGHT' if ok else 'WRONG', what, ' '.join(str(m) for m in more) if not ok or '-v' in sys.argv else ''))
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
def check(dst, log): r = run(['verify', dst, '--log', log, '--progress-json']); return r, r.last('verified') or {}
KINDS = (('a folder with a file in it', None), ('an empty folder', None), ('a folder that cannot be read at first', 'op=opendir,root=src,path=/U/thing,count=40,err=5'), ('a folder that is listed only in part', 'op=readdir,root=src,ends=/U/thing,skip=3,count=-1,err=5'), ('a folder that cannot be read at all', 'op=opendir,root=src,path=/U/thing,count=-1,err=5'))
OLD = (('small', 5000), ('large', 40 * MB), ('empty', 0), ('link', None), ('damaged', 5000))
only = [a for a in sys.argv[1:] if a[0] != '-']
for kind, fx in KINDS:
    for old, size in OLD:
        if only and not any(o in kind + ' ' + old for o in only): continue
        print('--- the %s one; %s' % (old, kind)); w = newdir('w', W); src, dst, log = w + '/src', w + '/dst', w + '/log'; roots = dict(src=src, dst=dst, log=log)
        put(src, 'U/other.mov', R.randbytes(3000), D); one = src + '/U/thing'
        if old == 'link': os.symlink('somewhere', one)
        else: put(src, 'U/thing', R.randbytes(size), D)
        was = None if old == 'link' else get(one); e = env_for('op=pread,root=src,path=/U/thing,from=4096,to=5000,count=-1,err=5', None, roots, log=w + '/fx0.log') if old == 'damaged' else None
        r = run(copy_args(src, dst, log), e); say(r.rc == (1 if old == 'damaged' else 0), 'first copy', brief(r), P(log))
        os.rename(one, w + '/thing'); os.mkdir(one)
        if kind != 'an empty folder': put(src, 'U/thing/in.txt', b'inside' * 9, D)
        if 'in part' in kind: put(src, 'U/thing/more.txt', b'more' * 9, D)
        time.sleep(1.1); rs = [run(copy_args(src, dst, log), env_for(fx, None, roots, log=w + '/fx%d.log' % k) if fx else None) for k in (1, 2)]
        for k in (1, 2):
            if 'at first' in kind: rs.append(run(copy_args(src, dst, log)))
        left = [x for x in os.listdir(dst + '/U') if x.startswith('thing') and x != 'thing']; aside = dst + '/U/' + (left or ['-'])[0]
        if 'at all' in kind:
            at = dst + '/U/thing'; say(not left and (os.path.islink(at) if old == 'link' else get(at) == was if old != 'damaged' else True), 'it stays where it is', left); say(rs[-1].rc == 1 and any(p[0] == 'DIR_UNREADABLE' for p in P(log)), 'the folder is named', brief(rs[-1]), P(log)); rs.append(run(copy_args(src, dst, log)))
            left = [x for x in os.listdir(dst + '/U') if x.startswith('thing') and x != 'thing']; aside = dst + '/U/' + (left or ['-'])[0]
        whole = old != 'damaged'; part = 'in part' in kind; bad = 1 if not whole or part else 0; fe = env_for(fx, None, roots, log=w + '/fx9.log') if part else None
        say(len(left) == 1 and (os.path.islink(aside) if old == 'link' else get(aside) == was if whole else True), 'it is kept under another name', left)
        say(rs[-1].rc == bad, 'the next copies', [brief(r) for r in rs], P(log))
        v, n = check(dst, log); say(v.rc == bad and n.get('missing', 0) == n.get('mismatch', 0) == 0, 'a check', brief(v))
        if old in ('small', 'large', 'damaged'):
            s = os.stat(aside); time.sleep(1.1); flip(aside, 100); os.utime(aside, (s.st_atime, s.st_mtime)); v, n = check(dst, log)
            say(v.rc == 1 and n.get('mismatch') == 1, 'a wrong byte in it: the check says so', brief(v)); r = run(copy_args(src, dst, log), fe); say(r.rc == 1 and (r.last('verified') or {}).get('mismatch') == 1, 'and so does the next copy', brief(r), P(log))
            time.sleep(1.1); flip(aside, 100); os.utime(aside, (s.st_atime, s.st_mtime)); r = run(copy_args(src, dst, log), fe); say(r.rc == bad and not (r.last('verified') or {}).get('mismatch'), 'put right again: all is well', brief(r), P(log))
            time.sleep(1.1); flip(aside, 200); os.utime(aside); r = run(copy_args(src, dst, log), fe); n = r.last('verified') or {}; say(r.rc == bad and not n.get('mismatch') and (n.get('changed') == 1 or not whole), 'the person has worked on it: named, not wrong', brief(r), P(log))
        os.rename(aside, w + '/deleted by the person'); rs = [run(copy_args(src, dst, log), fe) for k in (1, 2)]; p = P(log); n = rs[-1].last('verified') or {}
        say(rs[-1].rc == part and not n.get('missing') and [x[0] for x in p] in ([[]] if not part else [['DIR_PARTLY'], ['DIR_UNREADABLE']]), 'the person has deleted it: nobody asks for it any more', [brief(r) for r in rs], p)
        v, n = check(dst, log); say(v.rc == part and not n.get('missing'), 'a check after that', brief(v))
        df = [] if part else compare(src, dst); say(df == [], 'the copy is as the source', df)
print('%d wrong' % wrong); sys.exit(wrong > 0)
