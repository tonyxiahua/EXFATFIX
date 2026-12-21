# verify must see what is on the disk: bytes are changed in the image file, below the file system, while macOS still has the file in memory
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
def sh(*a): return subprocess.run(a, capture_output=True, text=True)
rnd = random.Random(99); t = 1760000000
sizes = {"a 900 bytes.xml": 900, "b 10000 bytes.jpg": 10_000, "c 1 MiB.jpg": 1 << 20, "d 5 MiB and a bit.mov": (5 << 20) + 123, "e 33 MiB and a bit.mov": (33 << 20) + 77, "f untouched.mov": 300_000, "g big untouched.mov": (34 << 20)}
def incore(p):
    """how many of the file's pages are in memory"""
    fd = os.open(p, os.O_RDONLY); n = os.fstat(fd).st_size; m = L.mmap(None, n, 1, 1, fd, 0); k = (n + 16383) // 16384; v = ctypes.create_string_buffer(k * 4); L.mincore(m, n, v); c = sum(1 for x in v.raw[:(n + 4095) // 4096 if os.sysconf("SC_PAGESIZE") == 4096 else k] if x & 1); L.munmap(m, n); os.close(fd); return c
def places(img, data):
    """where the 4 KiB blocks of a file are in the image"""
    out = {}; 
    with open(img, "rb") as f:
        f.seek(0, 2); end = f.tell(); f.seek(0); want = {data[i:i + 48]: i for i in range(0, len(data), 4096) if len(data) - i >= 48 or i == 0}; at = 0
        while at < end:
            b = f.read(8 << 20)
            if not b: break
            for k in range(0, len(b), 4096):
                i = want.get(b[k:k + 48])
                if i is not None: out[i] = at + k
            at += len(b)
    return out
def flip(img, at, n=1):
    with open(img, "r+b") as f: f.seek(at); b = f.read(n); f.seek(at); f.write(bytes(x ^ 0xFF for x in b)); f.flush(); os.fsync(f.fileno())
for fs, kind in (("HFS+J", "hfs"), ("APFS", "apfs")):
    img = f"{APFS}/img/w1_{kind}_{int(time.time())}.dmg"; print("==", fs, sh("hdiutil", "create", "-megabytes", "220", "-type", "UDIF", "-fs", fs, "-volname", "w1" + kind, "-nospotlight", img).stdout.strip().replace(APFS, "")); mp = f"{APFS}/mnt/w1_{kind}"; os.makedirs(mp, exist_ok=True)
    r = sh("hdiutil", "attach", "-nobrowse", "-noautofsck", "-mountpoint", mp, img); dev = [l.split()[0] for l in r.stdout.splitlines() if l.startswith("/dev/")][0]; print("  attached as", dev)
    try:
        W = newdir("w1_" + kind, AT); S = W + "/src"; D = mp + "/dst"; good = {}
        for n, k in sizes.items(): good[n] = rnd.randbytes(k); put(S + "/" + n, good[n], t)
        L1 = W + "/log1"; print("  copy, no verify        :", brief(copy(S, D, L1, verify=False))); sh("sync")
        for n in sizes: open(D + "/" + n, "rb").read()                                  # now everything is in memory
        print("     pages in memory before:", {n[:1]: incore(D + "/" + n) for n in sizes})
        hit = {}
        for n in list(sizes)[:5]:
            pl = places(img, good[n]); blocks = sorted(pl); i = blocks[len(blocks) // 2] if n[0] in "bd" else blocks[-1] if n[0] in "ce" else 0; off = (len(good[n]) - 1 - i) if n[0] == "e" else 17; hit[n] = (len(pl), (len(good[n]) + 4095) // 4096, i + off); flip(img, pl[i] + off)
        print("     changed below the file system (blocks found, blocks of the file, byte changed):", hit)
        print("     what a normal read still shows (memory):", {n[:1]: "good" if open(D + "/" + n, "rb").read() == good[n] else "BAD" for n in sizes}, "pages", {n[:1]: incore(D + "/" + n) for n in sizes})
        r = verify(D, L1); print("  verify                 :", brief(r)); print("     ", {v[3][:1]: v[0] for v in vrows(L1)})
        r = copy(S, D, L1); print("  copy --verify again    :", brief(r)); print("     the copy is right now:", {n[:1]: open(D + "/" + n, "rb").read() == good[n] for n in sizes}, problems(L1))
        # a second time, after everything has been found right
        sh("sync")
        for n in sizes: open(D + "/" + n, "rb").read()
        for n in ("f untouched.mov", "g big untouched.mov"): pl = places(img, good[n]); flip(img, pl[sorted(pl)[3]] + 5)
        r = verify(D, L1); print("  f and g changed, verify:", brief(r)); r = verify(D, L1, "--fresh"); print("  verify --fresh         :", brief(r)); print("     ", {v[3][:1]: v[0] for v in vrows(L1)})
        # another program holds the files: mapped and locked in memory
        print("  copy again             :", brief(copy(S, D, L1))); sh("sync"); held = []
        for n in ("b 10000 bytes.jpg", "c 1 MiB.jpg", "g big untouched.mov"):
            fd = os.open(D + "/" + n, os.O_RDONLY); m = L.mmap(None, len(good[n]), 1, 1, fd, 0); held.append((m, L.mlock(m, len(good[n])), ctypes.get_errno(), len(good[n]), fd)); ctypes.string_at(m, len(good[n])); pl = places(img, good[n]); flip(img, pl[sorted(pl)[2]] + 9)
        print("     b, c and g are mapped and locked in memory by another process:", [(h[1], h[2]) for h in held], "and changed below the file system"); r = verify(D, L1, "--fresh"); print("  verify --fresh         :", brief(r)); print("     ", {v[3][:1]: v[0] for v in vrows(L1)})
        for m, _, _, k, fd in held: L.munlock(ctypes.c_void_p(m), ctypes.c_size_t(k)); L.munmap(m, k); os.close(fd)
    finally:
        for i in range(6):
            x = sh("hdiutil", "detach", dev)
            if x.returncode == 0: break
            time.sleep(1)
        print("  detached:", x.returncode == 0)
