# The same with the files of the copy held by another process in several ways while verify runs
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac")); sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac/tests"))
from lib import *
def sh(*a): return subprocess.run(a, capture_output=True, text=True)
HOLD = '''
import ctypes, os, sys, time
L = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True); L.mmap.restype = ctypes.c_void_p; L.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int64]; L.mlock.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
for a in sys.argv[1:]:
    how, p = a.split("=", 1); fd = os.open(p, os.O_RDWR if how == "rwmap" else os.O_RDONLY); n = os.fstat(fd).st_size
    if how == "open": os.read(fd, n); continue
    m = L.mmap(None, n, 3 if how in ("rwmap", "private") else 1, 2 if how == "private" else 1, fd, 0); ctypes.string_at(m, n)
    if how == "lock": assert L.mlock(m, n) == 0
    if how == "lockpage": assert L.mlock(m, 16384) == 0          # one page only
print("held", flush=True); sys.stdin.read()
'''
rnd = random.Random(7); t = 1760000000; kinds = ["nothing", "open", "map", "private", "rwmap", "lock", "lockpage"]
def flip(img, at):
    with open(img, "r+b") as f: f.seek(at); b = f.read(1); f.seek(at); f.write(bytes([b[0] ^ 0xFF])); f.flush(); os.fsync(f.fileno())
for fs, kind in (("HFS+", "hfs"), ("APFS", "apfs")):
    img = f"{APFS}/img/w2_{kind}_{int(time.time())}.dmg"; sh("hdiutil", "create", "-megabytes", "60", "-type", "UDIF", "-fs", fs, "-volname", "w2" + kind, "-nospotlight", img); mp = f"{APFS}/mnt/w2_{kind}"; os.makedirs(mp, exist_ok=True)
    r = sh("hdiutil", "attach", "-nobrowse", "-noautofsck", "-mountpoint", mp, img); dev = [l.split()[0] for l in r.stdout.splitlines() if l.startswith("/dev/")][0]; h = None
    try:
        W = newdir("w2_" + kind, AT); S = W + "/src"; D = mp + "/dst"; LG = W + "/log"; data = {}
        for k in kinds: data[k] = rnd.randbytes(400_000); put(f"{S}/{k}.mov", data[k], t)
        print("==", fs, dev, "copy --verify", brief(copy(S, D, LG))); sh("sync"); blob = open(img, "rb").read(); at = {k: blob.index(data[k][200704:200704 + 64]) for k in kinds}; del blob
        h = subprocess.Popen(["/usr/bin/python3", "-I", "-c", HOLD] + [f"{k}={D}/{k}.mov" for k in kinds[1:]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True); print("   another process has them:", h.stdout.readline().strip())
        for k in kinds: flip(img, at[k] + 3)
        r = verify(D, LG, "--fresh"); print("   one byte of each changed below the file system; verify --fresh:", brief(r)); print("     ", {v[3][:-4]: v[0] for v in vrows(LG)})
        for k in kinds:
            fd = os.open(f"{D}/{k}.mov", os.O_RDONLY); m = L.mmap(None, 400_000, 1, 1, fd, 0); rc = L.msync(m, 400_000, 0x12); e = ctypes.get_errno() if rc else 0; L.munmap(m, 400_000); os.close(fd); print(f"      msync(MS_SYNC | MS_INVALIDATE) of {k}: {rc} {errno.errorcode.get(e, e)}", end=";")
        print(); h.stdin.close(); h.wait(); h = None
        r = verify(D, LG, "--fresh"); print("   after that process has ended; verify --fresh:", brief(r)); print("     ", {v[3][:-4]: v[0] for v in vrows(LG)})
    finally:
        if h: h.kill(); h.wait()
        for i in range(6):
            x = sh("hdiutil", "detach", dev)
            if x.returncode == 0: break
            time.sleep(1)
        print("  detached:", x.returncode == 0); os.unlink(img)
