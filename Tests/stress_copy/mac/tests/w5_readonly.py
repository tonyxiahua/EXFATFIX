# Does verify read from the disk when the copy's disk is mounted read-only?  With controls: is it the file system's memory or the image driver's?
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
def sh(*a): return subprocess.run(a, capture_output=True, text=True)
rnd = random.Random(); t = 1760000000; N = 700_000
def incore(p):
    fd = os.open(p, os.O_RDONLY); m = L.mmap(None, N, 1, 1, fd, 0); k = (N + 16383) // 16384; v = ctypes.create_string_buffer(k * 4); L.mincore(m, N, v); c = sum(1 for x in v.raw[:k] if x & 1); L.munmap(m, N); os.close(fd); return c
def nocache(p):
    fd = os.open(p, os.O_RDONLY); fcntl.fcntl(fd, fcntl.F_NOCACHE if hasattr(fcntl, "F_NOCACHE") else 48, 1); b = b""
    while True:
        x = os.read(fd, 1 << 20)
        if not x: break
        b += x
    os.close(fd); return b
def inval(p):
    fd = os.open(p, os.O_RDONLY); ctypes.set_errno(0); f = L.fsync(fd); fe = ctypes.get_errno(); m = L.mmap(None, N, 1, 1, fd, 0); ctypes.set_errno(0); r = L.msync(m, N, 0x12); e = ctypes.get_errno(); L.munmap(m, N); os.close(fd); return f"fsync {f} {errno.errorcode.get(fe, fe) if f else ''} msync {r} {errno.errorcode.get(e, e) if r else ''}"
for mode in (["-readonly"], []):
    for fs, kind in (("HFS+", "hfs"), ("APFS", "apfs")):
        W = newdir("w5_" + kind, AT); img = f"{APFS}/img/w5_{kind}_{time.time_ns() // 1000000}.dmg"; sh("hdiutil", "create", "-megabytes", "60", "-type", "UDIF", "-fs", fs, "-volname", "w5" + kind, "-nospotlight", img); mp = f"{APFS}/mnt/w5_{kind}"; os.makedirs(mp, exist_ok=True); dev = None
        def attach(*x):
            r = sh("hdiutil", "attach", "-nobrowse", "-noautofsck", *x, "-mountpoint", mp, img); return [l.split()[0] for l in r.stdout.splitlines() if l.startswith("/dev/")][0]
        def detach(dev):
            for i in range(10):
                x = sh("hdiutil", "detach", dev)
                if x.returncode == 0: return True
                time.sleep(1)
            return False
        S, D, LG = W + "/src", mp + "/dst", W + "/log"; data = {k: rnd.randbytes(N) for k in ("read normally", "read without memory", "never read", "untouched")}
        try:
            dev = attach()
            for k in data: put(f"{S}/{k}.mov", data[k], t)
            r = copy(S, D, LG); sh("sync"); detach(dev); dev = None; blob = open(img, "rb").read(); at = {k: blob.index(data[k][200704:200768]) for k in data}; del blob; dev = attach(*mode)
            print("==", fs, "mounted", "read-only" if any(mp in l and "read-only" in l for l in sh("mount").stdout.splitlines()) else "read-write", "| copy", brief(r)[:20])
            p = {k: f"{D}/{k}.mov" for k in data}; open(p["read normally"], "rb").read(); open(p["read normally"], "rb").read(); nocache(p["read without memory"]); print("   pages in memory:", {k: incore(p[k]) for k in data})
            for k in list(data)[:3]:
                with open(img, "r+b") as f: f.seek(at[k] + 5); x = f.read(1); f.seek(at[k] + 5); f.write(bytes([x[0] ^ 255])); f.flush(); os.fsync(f.fileno())
            q = "read without memory"; print("   changed in the image; control, the second read of a file that is not in memory shows:", "the change (the image driver keeps nothing)" if nocache(p[q]) != data[q] else "the old content", "| pages", incore(p[q]))
            r = verify(D, LG, "--fresh"); print("   verify --fresh:", brief(r), {v[3][:-4]: v[0] for v in vrows(LG)})
            k = "read normally"; print("   pages of 'read normally' in memory now:", incore(p[k]), "|", inval(p[k]), "| pages after that:", incore(p[k]), "| read without cache now:", "the change" if nocache(p[k]) != data[k] else "the old content (memory)")
            detach(dev); dev = attach(*mode); print("   after detaching and attaching again all three are bad:", all(open(p[k], "rb").read() != data[k] for k in list(data)[:3])); print("   verify --fresh then:", brief(verify(D, LG, "--fresh")))
        finally: print("   detached:", detach(dev) if dev else True)
