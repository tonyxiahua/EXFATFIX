# absurd values in every cell of the lists and in the small json files: no crash, no false "fine", the copy goes on
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('s01', SCR); src = d + '/src'
for i in range(5): put(src, 'c/%d.mov' % i, bytes([65 + i]) * (100 + i), mtime=1_700_000_000 + i)
put(src, 'leer.txt', b''); os.makedirs(src + '/leer'); os.symlink('c', src + '/link')
w = d + '/w'; r = new(src, w + '/dst', w + '/log'); assert r.rc == 0
w8 = d + '/w8'; r = old(src, w8 + '/dst', w8 + '/log'); assert r.rc == 0
def logs(w): return {f: get(w + '/log/' + f) for f in os.listdir(w + '/log') if os.path.isfile(w + '/log/' + f)}
SAVE = {w: logs(w), w8: logs(w8)}
VALUES = [b'', b'-', b'-1', b'0', b'9223372036854775807', b'-9223372036854775808', b'18446744073709551615', b'99999999999999999999999', b'1.7E+09', b'1e400', b'nan', b'inf', b'-0', b'\xff\xfe', b'A' * 5000, b'../../x', b'/etc/passwd', b'.', b'..', b'c', b'\\x00', b'c/0.mov/in']
n = 0; codes = {}; bad = 0
def restore(w):
    for f, b in SAVE[w].items(): wr(w + '/log/' + f, b)
def trial(what, w):
    global n, bad; n += 1
    outside = set(os.listdir(d))
    v = check(w + '/dst', w + '/log'); r = new(src, w + '/dst', w + '/log'); r2 = new(src, w + '/dst', w + '/log')
    codes[(v.rc, r.rc, r2.rc)] = codes.get((v.rc, r.rc, r2.rc), 0) + 1
    t = []
    for nm, x in (('verify', v), ('copy', r), ('copy again', r2)):
        if x.rc not in (0, 1, 2) or x.hung: t.append('%s CRASH rc %s %s' % (nm, x.rc, x.err.strip()[-160:]))
    if r.rc == 0 and compare(src, w + '/dst'): t.append('SAYS FINE BUT %s' % compare(src, w + '/dst')[:3])
    if r2.rc != 0: t.append('cannot get well: %s %s' % (brief(r2)[:160], [(a, b[:60], c[:40]) for a, b, c in probs(w + '/log') if a != 'same_disk'][:3]))
    if set(os.listdir(d)) != outside: t.append('WROTE OUTSIDE %s' % (set(os.listdir(d)) - outside))
    if t: bad += 1; print('%-60s %s' % (what, t), flush=True)
for ww, tag in ((w, '14 columns'), (w8, '8 columns')):
    full = SAVE[ww]['copy.manifest.tsv'].rstrip(b'\n').split(b'\n'); row = next(i for i, l in enumerate(full) if l.split(b'\t')[0] == b'OK' and b'c/2.mov' in l)
    for col in range(len(full[row].split(b'\t'))):
        for val in VALUES:
            restore(ww); c = full[row].split(b'\t'); c[col] = val; wr(ww + '/log/copy.manifest.tsv', b'\n'.join(full[:row] + [b'\t'.join(c)] + full[row + 1:]) + b'\n')
            trial('%s, column %d (%s) = %r' % (tag, col, full[0].split(b'\t')[col].decode(), val[:24]), ww)
print(n, 'trials so far,', bad, 'with a complaint', codes)
ver = SAVE[w]['copy_verify.verified.tsv'].rstrip(b'\n').split(b'\n'); print('verified:', ver[1])
for col in range(len(ver[1].split(b'\t'))):
    for val in VALUES:
        restore(w); c = ver[1].split(b'\t'); c[col] = val; wr(w + '/log/copy_verify.verified.tsv', b'\n'.join([ver[0], b'\t'.join(c)] + ver[2:]) + b'\n'); trial('verified, column %d = %r' % (col, val[:24]), w)
print(n, 'trials so far,', bad, 'with a complaint', codes)
for f in ('copy.source.json', 'copy.place.json', 'copy.result.json', 'copy_verify.place.json', 'copy_verify.state.json'):
    J = json.loads(SAVE[w][f]); print(f, J)
    for k in J:
        for val in (None, -1, 0, 2**32 - 1, 2**32, 2**63 - 1, -2**63, 2**64 - 1, 1e300, 1.5, '', 'x', [], {}, True):
            restore(w); wr(w + '/log/' + f, json.dumps(dict(J, **{k: val})).encode()); trial('%s %s = %r' % (f, k, val), w)
print(n, 'trials,', bad, 'with a complaint; codes (verify, copy, copy again):', codes); print(d)
