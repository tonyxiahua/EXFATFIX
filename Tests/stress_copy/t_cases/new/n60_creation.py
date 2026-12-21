import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# exFAT dates without a time zone move when the Mac's zone changes.  Here the clock goes back by one hour, and
#   a.mov, big.mov: were saved again exactly one hour after the copy, with the same size: now size and modification date are those of the copy
#   b.mov, large.mov: nothing was done to them, but only their creation date moves (the other one has a time zone): must be read once, not copied
#   c.mov: both dates move: the same version
import ctypes, struct
LIB = (_EXFAT_STRESS_HOME + '/rv2/proofs/reader/base/lib/libfx2.dylib')
T = 1_700_000_000
class AL(ctypes.Structure): _fields_ = [('n', ctypes.c_uint16), ('r', ctypes.c_uint16), ('c', ctypes.c_uint32), ('v', ctypes.c_uint32), ('d', ctypes.c_uint32), ('f', ctypes.c_uint32), ('k', ctypes.c_uint32)]
def settimes(p, bt, mt):
    a = AL(5, 0, 0x600, 0, 0, 0, 0); b = struct.pack('qqqq', bt, 0, mt, 0)
    if _libc.setattrlist(os.fsencode(p), ctypes.byref(a), b, len(b), 1) != 0: raise OSError(ctypes.get_errno(), p)
    s = os.stat(p); assert (int(s.st_birthtime), int(s.st_mtime)) == (bt, mt), (p, s)
for step in (-3600, 3600):
    W = newdir('n60', SCR + '/new'); R = random.Random(60); src, dst, log = W + '/src', W + '/dst', W + '/log'; roots = dict(src=src, dst=dst, log=log); bad = []
    first = {'a.mov': 5000, 'b.mov': 5000, 'c.mov': 5000, 'big.mov': 40 * MB, 'large.mov': 40 * MB}; was = {}
    for f, n in first.items(): was[f] = R.randbytes(n); put(src, f, was[f]); settimes(src + '/' + f, T, T)
    def go(what):
        e = env_for(None, None, roots); e['FX_PRETEND_SRC'] = 'exfat'; r = run(copy_args(src, dst, log), e)
        lines = [l.split('\t') for l in open(log + '/copy.manifest.tsv', encoding='utf-8').read().split('\n')[1:-1]]
        print('%+d %s: %s | list: %d lines | %s' % (step, what, brief(r), len(lines), [p for p in problems(log) if p[0] != 'same_disk'])); return r, lines
    time.sleep(2.2); r, l1 = go('run 1')
    # saved again (only one byte is another one in the large one), then the clock goes back or forth
    new = {'a.mov': R.randbytes(5000), 'big.mov': was['big.mov'][:30 * MB] + b'?' + was['big.mov'][30 * MB + 1:]}
    for f, d in new.items():
        with open(src + '/' + f, 'r+b') as h: h.write(d)
    z = {'a.mov': (T + step, T), 'big.mov': (T + step, T), 'b.mov': (T + step, T), 'large.mov': (T + step, T), 'c.mov': (T + step, T + step)}
    for f, (bt, mt) in z.items():
        if step > 0 and bt > mt:                    # (a creation date later than the modification: only exFAT can have that; HFS+ too, set in two goes)
            pass
        settimes(src + '/' + f, bt, mt)
    r, l2 = go('run 2')
    for f in first:
        want = new.get(f, was[f]); have = get(dst + '/' + f)
        if have != want: bad.append('%s: the copy has %s content' % (f, 'the OLD' if have == was[f] else 'another'))
    if r.rc != 0: bad.append('code %d' % r.rc)
    if r.last('copied').get('filesCopied', 0) > 3: bad.append('needless copies')
    kept = {sha(dst + '/' + f) for f in tree(dst) if os.path.isfile(dst + '/' + f)}
    for f in new:
        if hashlib.sha256(was[f]).hexdigest() not in kept: print('     the older version of %s is not kept' % f)
    r, l3 = go('run 3')
    if len(l3) != len(l2): bad.append('run 3 writes %d lines again' % (len(l3) - len(l2)))
    if r.rc != 0 or 'reading it to see' in get(log + '/copy.log').decode().split('run 3')[-1].split('FINISHED')[-1]: bad.append('run 3: code %d' % r.rc)
    n = get(log + '/copy.log').decode().count('reading it to see'); print('     read again to compare (large ones, all runs): %d' % n)
    if n > 2: bad.append('large ones read %d times' % n)
    print('%+d %s' % (step, 'RIGHT' if not bad else 'WRONG: ' + '; '.join(bad)))
