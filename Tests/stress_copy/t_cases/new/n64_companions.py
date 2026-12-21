import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# On a disk that keeps attributes in "._" files (exFAT) macOS answers EPERM when the attributes of such a file itself are asked for (seen on a real disk,
# 1123 times in one folder): nothing is missing then.  The same answer for an ordinary file, a folder, or another error for a "._" file is a problem.
W = newdir('n64', SCR + '/new'); wrong = 0
for name, rule, want in (('"._" file, EPERM', 'op=listxattr,root=src,path=._._film.mov,count=-1,err=1', (0, [])),
                         ('"._" file, EIO', 'op=listxattr,root=src,path=._._film.mov,count=-1,err=5', (1, ['FAILED_XATTR'])),
                         ('ordinary file, EPERM', 'op=listxattr,root=src,path=/d/clip.mov,count=-1,err=1', (1, ['FAILED_XATTR'])),
                         ('folder and what is in it, EPERM', 'op=listxattr,root=src,path=/d/sub,count=-1,err=1', (1, ['FAILED_XATTR', 'FAILED_XATTR'])),
                         ('nothing', None, (0, []))):
    w = newdir('w', W); src, dst, log = w + '/src', w + '/dst', w + '/log'; roots = dict(src=src, dst=dst, log=log); R = random.Random(64)
    for n in ('d/film.mov', 'd/clip.mov', 'd/._._film.mov', 'd/sub/a.txt'): put(src, n, R.randbytes(5000), 1_700_000_000)
    subprocess.run(['xattr', '-w', 'user.note', 'x', src + '/d/clip.mov'], check=True); time.sleep(1.1)
    for k in (1, 2):
        r = run(copy_args(src, dst, log), env_for(rule, None, roots, log=w + '/fx.log')); p = [x for x in problems(log) if x[0] != 'same_disk']
        f = sum('FIRED' in l for l in open(w + '/fx.log', errors='replace')) if os.path.exists(w + '/fx.log') else 0
        got = (r.rc, sorted(x[0] for x in p)); same = all(get(dst + '/' + n) == get(src + '/' + n) for n in ('d/film.mov', 'd/clip.mov', 'd/._._film.mov', 'd/sub/a.txt'))
        ok = got == want and same and (rule is None or f > 0); wrong += not ok
        print('%-22s run %d: %s  code %s %s, fault fired %d, contents %s' % (name, k, 'RIGHT' if ok else 'WRONG', got[0], p, f, 'right' if same else 'DIFFERENT'))
print('%d wrong' % wrong); sys.exit(wrong > 0)
