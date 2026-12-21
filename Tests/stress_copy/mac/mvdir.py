# mvdir.py SRC DST : moves a folder of plain files to another disk; a file is taken away here only after its copy was read back and is the same
import os, sys, hashlib, stat
src, dst = sys.argv[1:3]
assert not os.path.lexists(dst), dst
def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb', buffering=0) as f:
        while True:
            b = f.read(8 << 20)
            if not b: return h.hexdigest()
            h.update(b)
for d, ds, fs in os.walk(src):
    r = os.path.relpath(d, src); t = os.path.normpath(os.path.join(dst, r)); os.makedirs(t, exist_ok=True)
    for n in fs:
        a, b = os.path.join(d, n), os.path.join(t, n)
        s = os.lstat(a)
        if not stat.S_ISREG(s.st_mode): print('left', a); continue
        if s.st_size > 1 << 30 and s.st_blocks * 512 < s.st_size // 2: print('left, has holes: use pack_sparse.py', a); continue     # (HFS+ would store every zero)
        with open(a, 'rb', buffering=0) as f, open(b, 'xb', buffering=0) as g:
            while True:
                x = f.read(8 << 20)
                if not x: break
                g.write(x)
        if sha(a) != sha(b): print('NOT THE SAME', a); continue
        os.utime(b, ns=(s.st_atime_ns, s.st_mtime_ns)); os.unlink(a)
        print('moved', n, s.st_size)
for d, ds, fs in os.walk(src, topdown=False):
    try: os.rmdir(d)
    except OSError as e: print('stays', d, e.strerror)
