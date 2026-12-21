import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# A program that writes into a photo (rating, rotation, keywords) and gives it its dates back: same size, same dates, other content.
# A: it writes a new file and puts it in the place of the old one (the usual, safe way); B: it writes into the file itself.
class TS(ctypes.Structure): _fields_ = [('s', ctypes.c_long), ('n', ctypes.c_long)]
class AL(ctypes.Structure): _fields_ = [('bitmapcount', ctypes.c_ushort), ('reserved', ctypes.c_ushort), ('common', ctypes.c_uint32), ('vol', ctypes.c_uint32), ('dir', ctypes.c_uint32), ('file', ctypes.c_uint32), ('fork', ctypes.c_uint32)]
def birth(p, s, n=0):
    a = AL(5, 0, 0x200, 0, 0, 0, 0); t = TS(s, n); assert _libc.setattrlist(os.fsencode(p), ctypes.byref(a), ctypes.byref(t), ctypes.sizeof(t), 0) == 0
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    for how in 'AB':
        W = newdir('r26', base); R = random.Random(26); src, dst, log = W + '/src', W + '/dst', W + '/log'
        old = b'\xff\xd8' + b'Rating=3' + R.randbytes(5000); new = old.replace(b'Rating=3', b'Rating=5')
        p = put(src, 'photos/IMG_1.jpg', old); birth(p, 1_600_000_000); put(src, 'photos/IMG_2.jpg', R.randbytes(5000))
        a = run(copy_args(src, dst, log)); s = os.lstat(p); time.sleep(1.1)
        if how == 'A':
            q = put(src, 'photos/IMG_1.tmp', new); os.utime(q, ns=(s.st_atime_ns, s.st_mtime_ns)); birth(q, 1_600_000_000); os.rename(q, p)
        else:
            with open(p, 'r+b') as f: f.write(new)
            os.utime(p, ns=(s.st_atime_ns, s.st_mtime_ns))
        t = os.lstat(p); assert (s.st_size, s.st_mtime_ns, s.st_birthtime) == (t.st_size, t.st_mtime_ns, t.st_birthtime)
        b = run(copy_args(src, dst, log)); c = run(copy_args(src, dst, log)); v = run(['verify', dst, '--log', log, '--fresh'])
        print('%s %s: inode %s, change time %s' % (fs, how, 'same' if s.st_ino == t.st_ino else 'another', 'same' if s.st_ctime_ns == t.st_ctime_ns else 'another'))
        for n, r in (('copy 1', a), ('copy 2', b), ('copy 3', c)): print('   %s: %s' % (n, brief(r)))
        print('   verify --fresh: rc=%d %s' % (v.rc, v.out.strip()[-120:])); print('   problems.tsv:', [x for x in problems(log) if x[0] != 'same_disk'], ' differences between source and copy:', compare(src, dst))
