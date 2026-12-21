import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# exFAT keeps local time without a zone (disks written by cameras, Windows, older Macs): after a journey every date on the disk
# is some hours off for the Mac.  The disk is copied again after that, several times.  Which files are read and written again?
LIB = BASE + '/lib/libfx2.dylib'
import struct
class AL(ctypes.Structure): _fields_ = [('n', ctypes.c_uint16), ('r', ctypes.c_uint16), ('c', ctypes.c_uint32), ('v', ctypes.c_uint32), ('d', ctypes.c_uint32), ('f', ctypes.c_uint32), ('k', ctypes.c_uint32)]
def settimes(p, bt, mt):
    a = AL(5, 0, 0x600, 0, 0, 0, 0); b = struct.pack('qqqq', int(bt), 0, int(mt), 0); assert _libc.setattrlist(os.fsencode(p), ctypes.byref(a), b, len(b), 1) == 0
W = newdir('r29', SCR); R = random.Random(29); src, dst, log = W + '/disk', W + '/copy', W + '/log'; names = []
for d in ('Day 1', 'Day 2'):
    for i in range(1, 5): n = '%s/A%03d.mov' % (d, i); p = put(src, n, R.randbytes(4 << 20 if i == 1 else 30000)); settimes(p, 1_700_000_000 + i * 100, 1_700_000_000 + i * 100); names.append(n)
env = lambda: env_for(None, None, {'src': src, 'dst': dst, 'log': log}, extra={'FX_PRETEND_SRC': 'exfat'}); ino = lambda: {n: os.lstat(dst + '/' + n).st_ino for n in names}
def go(what):
    a = ino() if os.path.exists(dst) else {}; n = len(manifest(log)); r = run(copy_args(src, dst, log), env()); b = ino()
    print('%s: %s\n     read %s again: %s; new files in the copy: %s' % (what, brief(r), r.last('copied').get('bytesCopied'), [l[6] for l in manifest(log)[n:] if a], [x for x in names if a and a[x] != b[x]]))
go('copy 1'); go('copy 2')
for n in names: s = os.lstat(src + '/' + n); settimes(src + '/' + n, s.st_birthtime + 8 * 3600, s.st_mtime + 8 * 3600)
print('... all dates of the disk 8 hours later'); [go('copy %d' % k) for k in (3, 4, 5, 6)]
for n in names: s = os.lstat(src + '/' + n); settimes(src + '/' + n, s.st_birthtime - 8 * 3600, s.st_mtime - 8 * 3600)
print('... back home'); [go('copy %d' % k) for k in (7, 8)]
