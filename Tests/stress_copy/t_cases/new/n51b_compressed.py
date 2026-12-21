import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
W = newdir('n51b', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'; os.makedirs(src); got = []
for top in ('/System/Library/CoreServices', '/usr/share/dict', '/System/Library/Templates', '/usr/share/man/man1'):
    for r, ds, fs in os.walk(top):
        for f in fs:
            p = os.path.join(r, f); st = os.lstat(p)
            if stat.S_ISREG(st.st_mode) and st.st_flags & 0x20 and 1000 < st.st_size < 5_000_000: got.append(p)
        if len(got) > 12: break
    if len(got) > 12: break
for i, p in enumerate(got[:12]): subprocess.run(['/usr/bin/ditto', p, src + '/%02d %s' % (i, os.path.basename(p))])
print('compressed files on the source:', sum(1 for f in os.listdir(src) if os.lstat(src + '/' + f).st_flags & 0x20), 'of', len(os.listdir(src)))
r = run(copy_args(src, dst, log)); print(brief(r), [p for p in problems(log) if p[0] != 'same_disk'], '| as the source:', compare(src, dst)); print('compressed in the copy:', sum(1 for f in os.listdir(dst) if os.lstat(dst + '/' + f).st_flags & 0x20)); r = run(copy_args(src, dst, log)); print('again:', brief(r))
