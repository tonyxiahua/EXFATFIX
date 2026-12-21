# do the file numbers that the Mac gives on an exFAT disk stay the same over days and mounts?  (stat only; nothing is read or written)
import os, random, sys, signal
signal.alarm(100)
man, src, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
last = {}
with open(man, encoding='utf-8', errors='surrogateescape') as f:
    next(f)
    for l in f:
        p = l.rstrip('\n').split('\t')
        if len(p) >= 8 and p[0] == 'OK': last[p[6]] = p
print('rows', len(last))
ks = random.Random(5).sample(list(last), n)
same = other = gone = zero = 0; show = []
for k in ks:
    p = last[k]; rel = k.replace('\\t', '\t').replace('\\n', '\n').replace('\\r', '\r').replace('\\\\', '\\')
    try: st = os.lstat(os.path.join(src, rel))
    except OSError as e: gone += 1; continue
    if st.st_size != int(p[1]) or int(st.st_mtime) != int(p[2]): print('changed', k[:80]); continue
    if st.st_size == 0: zero += 1
    if st.st_ino == int(p[4]): same += 1
    else:
        other += 1
        if len(show) < 6: show.append((p[4], st.st_ino, st.st_size))
print('same number', same, '| another number', other, '| gone', gone, '| empty files', zero); print(show)
