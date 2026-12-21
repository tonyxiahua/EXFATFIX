import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# very deep folders: does the recursion hold?  the source reachable, the copy at the limit
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
W = newdir('r06', SCR); src, dst, log = W + '/s', W + '/dst_with_a_longer_name', W + '/log'
d = src; n = 0
while len(d) < 1010: d += '/a'; n += 1
os.makedirs(d); open(src + '/x', 'w').write('x')
open(d + '/f', 'w').write('deep') if len(d) + 2 < 1024 else None
print('depth', n, 'length of the source path', len(d))
r = run(copy_args(src, dst, log)); print(brief(r), '%.1f s' % r.secs); pr = P(log); print(len(pr), [(p[0], p[1][:60], p[2][:20] + '...%d' % len(p[2])) for p in pr][:4])
W2 = newdir('r06', SCR); dst, log = W2 + '/d', W2 + '/l'
d = W2 + '/s'; src = d; n = 0
while len(d) < 1000: d += '/b'; n += 1
os.makedirs(d); open(d + '/f', 'w').write('deep'); print('depth', n)
r = run(copy_args(src, dst, log)); print(brief(r), '%.1f s' % r.secs); pr = P(log); print(len(pr), [(p[0], p[1][:60], p[2][:20] + '...%d' % len(p[2])) for p in pr][:4]); print(r.err[-300:])
