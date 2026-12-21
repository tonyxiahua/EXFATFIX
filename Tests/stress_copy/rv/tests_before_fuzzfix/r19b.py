import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
# R19 again: which timings lose a card's file although its own copy ended with rc 0?
def clean(p): return [x for x in p if 'same_disk' not in x]
for tag, size, ms, lead in (('big, card 2 slower', 80 << 20, (5, 120), 0.3), ('big, card 2 starts later', 80 << 20, (60, 60), 0.5), ('24 MB, card 2 slower', 24 << 20, (20, 200), 0.2), ('24 MB, same speed', 24 << 20, (60, 60), 0.1)):
    W = place('r19_' + tag.replace(' ', '_').replace(',', '')); dst = W + '/dst'; g = {}; ps = []
    for k in (1, 2): g[k] = h(wr('%s/card%d/C0001.MP4' % (W, k), bytes([k]) * size))
    for k in (1, 2): ps.append(start(['copy', '%s/card%d' % (W, k), dst, '--log', '%s/log%d' % (W, k), '--speed', 'full', '--verify', '--progress-json'], ['pread|p=/card%d/|ms=%d' % (k, ms[k - 1])])); time.sleep(lead)
    [p.communicate() for p in ps]; have = {}
    for f in sorted(os.listdir(dst)): d = rd(dst + '/' + f); have[f] = 'card 1' if h(d) == g[1] else 'card 2' if h(d) == g[2] else {v: d[::4096].count(v) for v in set(d[::4096])}
    say('== %s: rc %s | in the folder: %s | notes %s %s' % (tag, [p.returncode for p in ps], have, clean(problems(W + '/log1')), clean(problems(W + '/log2'))))
    say('     verify afterwards: card 1 rc %s, card 2 rc %s' % tuple(verify(dst, '%s/log%d' % (W, k)).rc for k in (1, 2)), '| --fresh:', [verify(dst, '%s/log%d' % (W, k), True).rc for k in (1, 2)])
