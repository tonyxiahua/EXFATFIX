# Only reads two old lists of the same exFAT disk and prints counts (no names): does a file keep its number (inode) there from one day to the next?
import os as _os_env; _EXFAT_WORK = _os_env.environ.get("EXFAT_WORK") or _os_env.sys.exit("set EXFAT_WORK first, see Tests/README.md")
import zlib
L = (_EXFAT_WORK + '/logs/')
def rows(p):
    with open(p, 'rb', buffering=8 << 20) as f:
        for l in f: yield l.rstrip(b'\n').split(b'\t')
it = rows(L + 'inventory_pass1.tsv'); head = next(it); a = {}; kinds = {}
for c in it:
    if len(c) < 6: continue
    kinds[c[0]] = kinds.get(c[0], 0) + 1
    if zlib.crc32(c[5]) % 10 == 0 and int(c[2] or 0) > 0: a[c[5]] = (c[1], c[2])
print('list 1:', head, 'kinds', {k.decode(): v for k, v in list(kinds.items())[:6]}, 'sample', len(a))
it = rows(L + 'copy_main.manifest.tsv'); head = next(it); n = same = other = size = zero = 0; seen = set()
for c in it:
    if len(c) < 7 or c[0] != b'OK': continue
    x = a.get(c[6]) or a.get(b'/' + c[6]) or a.get(b'./' + c[6])
    if not x: continue
    n += 1
    if x[1] != c[1]: size += 1
    elif x[0] == c[4]: same += 1
    else: other += 1
    if c[4] in (b'', b'0', b'-'): zero += 1
print('list 2:', head[:8], 'in both', n, 'same number', same, 'OTHER number', other, 'other size', size, 'no number', zero)
