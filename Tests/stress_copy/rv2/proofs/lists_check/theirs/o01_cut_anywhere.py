# the list cut at any byte, or with random lines lost / doubled / swapped: verify alone must not say "fine" with a shorter list; the copy goes on, nothing twice, nothing lost
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('o01', SCR); src = d + '/src'
for i in range(9): put(src, 'c/%d_片.mov' % i, bytes([65 + i]) * (100 + i), mtime=1_700_000_000 + i)
put(src, 'a\tb\nc.txt', b'odd'); os.makedirs(src + '/leer'); os.symlink('c', src + '/link')
w = d + '/w'; r = new(src, w + '/dst', w + '/log'); assert r.rc == 0
full = get(w + '/log/copy.manifest.tsv'); ver = get(w + '/log/copy_verify.verified.tsv'); LOGS = {f: get(w + '/log/' + f) for f in os.listdir(w + '/log') if os.path.isfile(w + '/log/' + f)}
before = contents(w + '/dst'); names = set(tree(w + '/dst'))
rnd = random.Random(7); n = 0; bad = 0; codes = {}
def restore():
    for f, b in LOGS.items(): wr(w + '/log/' + f, b)
def trial(what, b):
    global n, bad; n += 1
    restore(); wr(w + '/log/copy.manifest.tsv', b)
    v = check(w + '/dst', w + '/log'); r = new(src, w + '/dst', w + '/log'); v2 = check(w + '/dst', w + '/log')
    same = b.split(b'\n')[1:] and sorted(set(b.rstrip(b'\n').split(b'\n')[1:])) == sorted(set(full.rstrip(b'\n').split(b'\n')[1:]))
    codes[(v.rc, r.rc, v2.rc)] = codes.get((v.rc, r.rc, v2.rc), 0) + 1
    t = []
    if v.rc == 0 and not same: t.append('VERIFY SAYS FINE')
    if r.rc != 0 or compare(src, w + '/dst'): t.append('copy ' + brief(r)[:200] + str(compare(src, w + '/dst')[:3]))
    if v2.rc != 0: t.append('verify afterwards rc %s' % v2.rc)
    more = set(tree(w + '/dst')) - names
    if more: t.append('MORE FILES %s' % sorted(more)[:3])
    lost = [x for k, x in before.items() if k not in contents(w + '/dst')]
    if lost: t.append('LOST %s' % lost)
    if t: bad += 1; print(what, t, flush=True)
for at in sorted(rnd.sample(range(len(full)), 90)): trial('cut at %d of %d' % (at, len(full)), full[:at])
rows = full.rstrip(b'\n').split(b'\n')
for k in range(60):
    x = rows[1:]; how = k % 4
    if how == 0: x = [l for l in x if rnd.random() > 0.3]
    elif how == 1: x = [l for l in x for _ in range(rnd.choice([1, 1, 2, 3]))]
    elif how == 2: rnd.shuffle(x)
    else: i = rnd.randrange(len(x)); at = rnd.randrange(len(x[i])); x[i] = x[i][:at]      # a torn line in the middle, the rest after it
    trial('kind %d' % how, b'\n'.join([rows[0]] + x) + b'\n')
for k in range(0):
    b = bytearray(full); at = rnd.randrange(len(rows[0]) + 1, len(full)); b[at] ^= 1 << rnd.randrange(8); trial('byte %d changed: %r' % (at, bytes(b[max(0, at - 12):at + 12])), bytes(b))
print(n, 'trials,', bad, 'with a complaint; codes of (verify, copy --verify, verify):', codes)
print(d)
