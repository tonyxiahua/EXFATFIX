# The list of what was copied was changed by a program or cut; then the copy goes on with it.  Lists of 1.2.1 (8 columns) and of 1.2.2 (14).
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
only = sys.argv[1:] 
d = newdir('d01', SCR)
src = d + '/src'
small_tree(src, n=12)
base = {}
for name, f in (('old', old), ('new', new)):
    base[name] = ('%s/dst_%s' % (d, name), '%s/log_%s' % (d, name))
    r = f(src, base[name][0], base[name][1]); assert r.rc == 0, brief(r)

def ls(b): return b.split(b'\n')
def numbers(b, crlf=True):            # what a spreadsheet writes: cells with a quote, a comma or a line end in quotes, quotes doubled; numbers as it likes
    out = []
    for l in b.rstrip(b'\n').split(b'\n'):
        cells = []
        for c in l.split(b'\t'):
            if c.isdigit() and len(c) > 15: c = ('%.5E' % int(c)).encode()
            if c[:1] == b'=': c = b'2'
            if c == b'TRUE': c = b'TRUE'
            if b'"' in c or b',' in c or c != c.strip(): c = b'"' + c.replace(b'"', b'""') + b'"'
            cells.append(c)
        out.append(b'\t'.join(cells))
    e = b'\r\n' if crlf else b'\n'
    return e.join(out) + e
M = {
 'crlf': lambda b: b.replace(b'\n', b'\r\n'),
 'cr only': lambda b: b.replace(b'\n', b'\r'),
 'utf16': lambda b: b.decode('utf-8').encode('utf-16'),
 'bom': lambda b: b'\xef\xbb\xbf' + b,
 'macroman read as, saved utf8': lambda b: b.decode('mac_roman').encode('utf-8'),
 'spreadsheet': numbers,
 'spreadsheet lf': lambda b: numbers(b, False),
 'no last newline': lambda b: b[:-1],
 'header gone': lambda b: b[b.index(b'\n') + 1:],
 'empty': lambda b: b'',
 'header only': lambda b: b[:b.index(b'\n') + 1],
 'cut in the middle': lambda b: b[:len(b) // 2],
 'cut at the start': lambda b: b[len(b) // 2:],
 'every 3rd line lost': lambda b: b'\n'.join(l for i, l in enumerate(ls(b)) if i == 0 or i % 3),
 'every line twice': lambda b: ls(b)[0] + b'\n' + b''.join(l + b'\n' + l + b'\n' for l in ls(b)[1:] if l),
 'sorted': lambda b: ls(b)[0] + b'\n' + b''.join(sorted(l + b'\n' for l in ls(b)[1:] if l)),
 'blank lines': lambda b: b.replace(b'\n', b'\n\n'),
 'zeros at the end': lambda b: b + b'\0' * 4096,
 'zeros instead of the end': lambda b: b[:len(b) * 2 // 3] + b'\0' * (len(b) // 3),
 'tabs to spaces': lambda b: b.replace(b'\t', b'    '),
 'spaces at line ends': lambda b: b.replace(b'\n', b' \n'),
 'a column added': lambda b: b.replace(b'\n', b'\tnote\n'),
}
for what, m in M.items():
    if only and not any(o in what for o in only): continue
    for name in ('old', 'new'):
        k = '%s_%s' % (what.replace(' ', '_').replace(',', ''), name)
        dst, log = d + '/dst__' + k, d + '/log__' + k
        cp(base[name][0], dst); cp(base[name][1], log)
        p = log + '/copy.manifest.tsv'
        wr(p, m(get(p)))
        had = contents(dst)
        r = new(src, dst, log)
        t = truth(src, dst, log, r)
        ex = extra(src, dst)
        lost = [v for h, v in had.items() if h not in contents(dst)]
        ps = [q for q in probs(log, cap=400) if q[0] != 'same_disk']
        print('== %-30s %s: %s' % (what, name, brief(r)))
        if t: print('     COMPLAINT', str(t)[:700])
        if ex: print('     NOT ON THE SOURCE (%d)' % len(ex), [ascii(x) for x in ex[:6]])
        if lost: print('     LOST', lost[:5])
        if ps: print('     problems (%d)' % len(ps), [tuple(map(ascii, q)) for q in ps[:3]])
        v = check(dst, log)
        r2 = new(src, dst, log); t2 = truth(src, dst, log, r2)
        if v.rc or t2 or r2.last('copied').get('filesCopied'): print('     then: verify alone rc %s %s; again %s %s' % (v.rc, v.out.strip()[-160:], brief(r2), str(t2)[:300]))
print(d)
