# pack_sparse.py pack DIR OUT   : puts the files of DIR (16 TiB images with holes) into one file OUT, only what is really in them; reads it back; only then are they taken away in DIR
# pack_sparse.py unpack OUT DIR : makes them again (on a disk that knows holes: APFS)
import sys, os, json, hashlib, stat
how, a, b = sys.argv[1:4]
def extents(f, size):
    at, out = 0, []
    while at < size:
        try: s = os.lseek(f, at, os.SEEK_DATA)
        except OSError: break
        e = os.lseek(f, s, os.SEEK_HOLE); out.append((s, e - s)); at = e
    return out
def blocks(f, ex):
    for s, n in ex:
        while n:
            d = os.pread(f, min(n, 8 << 20), s)
            if not d: raise SystemExit('short read')
            yield s, d
            s += len(d); n -= len(d)
if how == 'pack':
    assert not os.path.exists(b); done = []
    with open(b, 'xb') as o:
        for d, _, fs in os.walk(a):
            for n in sorted(fs):
                p = os.path.join(d, n)
                if not stat.S_ISREG(os.lstat(p).st_mode): print('left', p); continue      # (a link, or a pipe: opening that would wait for ever)
                f = os.open(p, os.O_RDONLY); size = os.fstat(f).st_size; ex = extents(f, size); h = hashlib.sha256()
                o.write(json.dumps(dict(name=os.path.relpath(p, a), size=size, extents=ex)).encode() + b'\n')
                for _, x in blocks(f, ex): o.write(x); h.update(x)
                o.write(h.hexdigest().encode() + b'\n'); os.close(f); done.append(p)
        o.flush(); os.fsync(o.fileno())
    n = 0
    with open(b, 'rb') as o:
        for p in done:
            j = json.loads(o.readline()); assert os.path.join(a, j['name']) == p; h = hashlib.sha256(); left = sum(x[1] for x in j['extents'])
            while left: x = o.read(min(left, 8 << 20)); assert x; h.update(x); left -= len(x)
            assert o.readline().strip().decode() == h.hexdigest(), p; n += 1
    assert n == len(done)
    for p in done: os.unlink(p)
    print(n, 'files packed and read back,', os.path.getsize(b) >> 20, 'MB in', b)
else:
    with open(a, 'rb') as o:
        while True:
            l = o.readline()
            if not l: break
            j = json.loads(l); p = os.path.join(b, j['name']); os.makedirs(os.path.dirname(p), exist_ok=True); f = os.open(p, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o644); os.ftruncate(f, j['size'])
            for s, n in j['extents']:
                while n: x = o.read(min(n, 8 << 20)); os.pwrite(f, x, s); s += len(x); n -= len(x)
            o.readline(); os.close(f); print(p)
