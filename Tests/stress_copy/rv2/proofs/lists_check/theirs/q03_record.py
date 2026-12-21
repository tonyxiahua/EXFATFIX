# the record of a half-copied large file (T.partial/HASH.tsv), or the half file itself, damaged before 1.2.2 goes on
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('q03', BASE)
A = os.urandom(MB) * 48
w0 = newdir('w0', d); s = d + '/src'; put(s, 'big.mov', A); put(s, 'small.txt', b'x')
e = env_for('op=pread,path=/src/big.mov,skip=5,count=1,sig=9', None, dict(src=s, dst=w0 + '/dst', log=w0 + '/log')); r = run(copy_args(s, w0 + '/dst', w0 + '/log', verify=False), env=e)
rec = [f for f in os.listdir(w0 + '/log/copy.partial')][0]; REC = get(w0 + '/log/copy.partial/' + rec); L = REC.rstrip(b'\n').split(b'\n')
print('killed rc', r.rc, rec, len(L), 'lines; half file', os.path.getsize(w0 + '/dst/big.mov.exfatdoctor_partial') // MB, 'MB')
for l in L[:3]: print('   ', l[:200])
def case(what, f):
    w = newdir('w', d); os.makedirs(w + '/log/copy.partial'); cp(w0 + '/dst', w + '/dst')
    for x in os.listdir(w0 + '/log'):
        if os.path.isfile(w0 + '/log/' + x): wr(w + '/log/' + x, get(w0 + '/log/' + x))
    wr(w + '/log/copy.partial/' + rec, REC); f(w + '/log/copy.partial/' + rec, w + '/dst/big.mov.exfatdoctor_partial')
    r = new(s, w + '/dst', w + '/log'); right = os.path.isfile(w + '/dst/big.mov') and get(w + '/dst/big.mov') == A
    left = [x for x in tree(w + '/dst') if 'partial' in x]; v = check(w + '/dst', w + '/log')
    flag = '' if r.rc == 0 and right and v.rc == 0 else '   <<<<<<'
    print('%-44s %s  content %s, left %s, log %s%s' % (what, brief(r)[:120], 'right' if right else 'WRONG', left, [m[:70] for m in r.logs() if 'big.mov' in m][:2], flag), flush=True)
case('as it was', lambda r, p: None)
case('record empty', lambda r, p: wr(r, b'')); case('record cut', lambda r, p: wr(r, REC[:len(REC) * 2 // 3])); case('record zeros', lambda r, p: wr(r, b'\0' * len(REC)))
case('record away', lambda r, p: os.rename(r, r + '.away')); case('record a folder', lambda r, p: (os.rename(r, r + '.away'), os.makedirs(r)))
case('record: every line twice', lambda r, p: wr(r, b'\n'.join(x for l in L for x in (l, l)) + b'\n')); case('record: lines shuffled', lambda r, p: wr(r, b'\n'.join([L[0]] + L[:0:-1]) + b'\n'))
row = L[-1].split(b'\t')
for c in range(len(row)):
    for v in (b'-1', b'9223372036854775807', b'18446744073709551615', b'', b'0', b'4'):
        case('last line, column %d = %s' % (c, v.decode()), lambda r, p, c=c, v=v: wr(r, b'\n'.join(L[:-1] + [b'\t'.join(row[:c] + [v] + row[c + 1:])]) + b'\n'))
case('half file cut to 5 MB', lambda r, p: os.truncate(p, 5 * MB)); case('half file longer than the file', lambda r, p: os.truncate(p, 60 * MB)); case('half file: one byte wrong in piece 0', lambda r, p: flip(p, 1000))
case('half file away', lambda r, p: os.rename(p, p[:-8] + 'away')); case('half file a folder', lambda r, p: (os.rename(p, p[:-8] + 'away'), os.makedirs(p))); case('half file a link', lambda r, p: (os.rename(p, p[:-8] + 'away'), os.symlink('/private/tmp/nowhere_rv2', p)))
case('half file read-only', lambda r, p: os.chmod(p, 0o444)); case('half file no rights', lambda r, p: os.chmod(p, 0))
print(d)
