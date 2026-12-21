#!/usr/bin/python3 -I
"""rehearse.py NEWDIR COPIER FOLDER... : real folders of the finished backup are copied (Expansion is only read) and compared with the
checksums that were taken when the backup was made; and names, sizes, dates, marks and attributes with the source."""
import os as _os_env; _EXFAT_REAL_BACKUP = _os_env.environ.get("EXFAT_REAL_BACKUP") or _os_env.sys.exit("set EXFAT_REAL_BACKUP first, see Tests/README.md"); _EXFAT_REAL_SOURCE = _os_env.environ.get("EXFAT_REAL_SOURCE") or _os_env.sys.exit("set EXFAT_REAL_SOURCE first, see Tests/README.md"); _EXFAT_WORK = _os_env.environ.get("EXFAT_WORK") or _os_env.sys.exit("set EXFAT_WORK first, see Tests/README.md")
import sys, os, subprocess, time, json, hashlib, ctypes, collections
new, exe = sys.argv[1:3]
TOP, LIST = (_EXFAT_REAL_SOURCE), (_EXFAT_WORK + '/logs/lacie_copy/lacie_copy.manifest.tsv')
assert not new.startswith((_EXFAT_REAL_BACKUP)); os.makedirs(new, exist_ok=bool(os.environ.get('COMPARE_ONLY')))
libc = ctypes.CDLL(None, use_errno=True)
def attrs(p):
    b = os.fsencode(p); n = libc.listxattr(b, None, ctypes.c_size_t(0), 1)
    if n <= 0: return {}
    buf = ctypes.create_string_buffer(n); n = libc.listxattr(b, buf, ctypes.c_size_t(n), 1); out = {}
    for k in buf.raw[:n].split(b'\0'):
        if not k: continue
        m = libc.getxattr(b, k, None, ctypes.c_size_t(0), 0, 1); v = ctypes.create_string_buffer(max(m, 1)); m = libc.getxattr(b, k, v, ctypes.c_size_t(max(m, 0)), 0, 1)
        out[k] = hashlib.sha256(v.raw[:max(m, 0)]).hexdigest()[:16]
    return out
def tree(top):
    out = {}
    for d, ds, fs in os.walk(os.fsencode(top)):
        for n in ds + fs:
            p = os.path.join(d, n); s = os.lstat(p); out[os.path.relpath(p, os.fsencode(top))] = (oct(s.st_mode >> 12), s.st_size if n in fs else 0, s.st_mtime_ns, int(s.st_birthtime), s.st_flags & 0xffff, oct(s.st_mode & 0o7777), attrs(p))
    return out
want = {}
for l in open(LIST, encoding='utf-8', errors='surrogateescape'):
    c = l.rstrip('\n').split('\t')
    if len(c) >= 8 and c[7].split('/')[0] in sys.argv[3:] and len(c[5]) == 64: want[c[7]] = c[5]
print('the backup\'s list has', len(want), 'files of these folders', flush=True)
for f in sys.argv[3:]:
    src, dst, log = TOP + '/' + f, new + '/' + f, new + '/log/' + f
    for step in () if os.environ.get('COMPARE_ONLY') else ('copy', 'again'):      # COMPARE_ONLY=1: a finished rehearsal is only compared
        t = time.time(); r = subprocess.run([exe, 'copy', src, dst, '--log', log, '--verify', '--speed', 'full'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT); t = time.time() - t
        print('%-5s rc %d in %.0f s' % (step, r.returncode, t), '|', f, '|', r.stdout.decode(errors='replace').strip().split('\n')[-1][:200], flush=True)
    rows = [l.rstrip('\n').split('\t') for l in open(log + '/copy.manifest.tsv', encoding='utf-8', errors='surrogateescape')][1:]
    a, b = tree(src), tree(dst); n = sum(v[1] for v in a.values()); bad = []
    for c in rows:
        if c[0] != 'OK': bad.append((c[0], c[6])); continue
        w = want.get(f + '/' + c[6])
        if w is None: bad.append(('not in the old list', c[6]))
        elif w != c[5]: bad.append(('OTHER CONTENT', c[6]))
    listed = {c[6] for c in rows}; missing = [k for k in want if k.startswith(f + '/') and k[len(f) + 1:] not in listed]
    kinds = collections.Counter()
    for k in set(a) | set(b):
        if k not in a or k not in b: kinds['only in ' + ('copy' if k in b else 'source')] += 1; bad.append(('NOT BOTH', k)); continue
        for i, what in enumerate(('kind', 'size', 'mtime', 'birthtime', 'flags', 'rights', 'attributes')):
            if a[k][i] != b[k][i]: kinds[what] += 1; len(bad) < 40 and bad.append((what, k, a[k][i], b[k][i]))
    print('      %d files in the list, %.1f GB, %.0f MB/s for copy and check together; checksums as in the backup\'s list: %s; missing: %d; different: %s' % (len(rows), n / 1e9, 2 * n / 1e6 / max(t, 1) if False else 0, not any(x[0] in ('OTHER CONTENT', 'not in the old list') for x in bad), len(missing), dict(kinds)), flush=True)
    for x in (bad + missing)[:12]: print('        ', str(x)[:300], flush=True)
print('REHEARSAL DONE', time.strftime('%H:%M:%S'))
