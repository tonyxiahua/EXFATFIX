# cmp_attrs.py SRC DST : which extended attributes differ (only names and lengths are shown)
import sys, os, ctypes, collections, hashlib
libc = ctypes.CDLL(None, use_errno=True); src, dst = map(os.fsencode, sys.argv[1:3])
def attrs(b):
    n = libc.listxattr(b, None, ctypes.c_size_t(0), 1)
    if n <= 0: return {}
    buf = ctypes.create_string_buffer(n); n = libc.listxattr(b, buf, ctypes.c_size_t(n), 1); out = {}
    for k in buf.raw[:n].split(b'\0'):
        if not k: continue
        m = libc.getxattr(b, k, None, ctypes.c_size_t(0), 0, 1); e = ctypes.get_errno(); v = ctypes.create_string_buffer(max(m, 1)); m = libc.getxattr(b, k, v, ctypes.c_size_t(max(m, 0)), 0, 1)
        out[k.decode()] = (m, hashlib.sha256(v.raw[:max(m, 0)]).hexdigest()[:8])
    return out
c = collections.Counter(); ex = {}
for d, ds, fs in os.walk(src):
    for n in ds + fs:
        p = os.path.join(d, n); r = os.path.relpath(p, src); q = os.path.join(dst, r); a, b = attrs(p), attrs(q)
        if a == b: continue
        for k in set(a) | set(b):
            if a.get(k) != b.get(k):
                w = (k, 'missing in the copy' if k not in b else 'only in the copy' if k not in a else 'other value', 'folder' if n in ds else 'file')
                c[w] += 1; ex.setdefault(w, (os.fsdecode(r), a.get(k), b.get(k)))
for w, n in c.most_common(): print(n, w, '| e.g.', str(ex[w])[:260])
print('done')
