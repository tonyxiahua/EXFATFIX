# The calls that throw a file's pages out of memory are refused (mmap, msync): does verify say so?
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
def sh(*a): return subprocess.run(a, capture_output=True, text=True)
rnd = random.Random(8); t = 1760000000
def flip(img, at):
    with open(img, "r+b") as f: f.seek(at); b = f.read(1); f.seek(at); f.write(bytes([b[0] ^ 0xFF])); f.flush(); os.fsync(f.fileno())
for fs, kind in (("HFS+", "hfs"), ("APFS", "apfs")):
    img = f"{APFS}/img/w3_{kind}_{int(time.time())}.dmg"; sh("hdiutil", "create", "-megabytes", "60", "-type", "UDIF", "-fs", fs, "-volname", "w3" + kind, "-nospotlight", img); mp = f"{APFS}/mnt/w3_{kind}"; os.makedirs(mp, exist_ok=True)
    r = sh("hdiutil", "attach", "-nobrowse", "-noautofsck", "-mountpoint", mp, img); dev = [l.split()[0] for l in r.stdout.splitlines() if l.startswith("/dev/")][0]
    try:
        W = newdir("w3_" + kind, AT); S = W + "/src"; D = mp + "/dst"; LG = W + "/log"; data = rnd.randbytes(400_000); put(S + "/a.mov", data, t); print("==", fs, dev, "copy --verify", brief(copy(S, D, LG))); sh("sync")
        at = open(img, "rb").read().index(data[200704:200704 + 64]); open(D + "/a.mov", "rb").read(); flip(img, at + 3); print("   one byte is wrong on the disk, the right one is still in memory:", open(D + "/a.mov", "rb").read() == data)
        for title, f in (("mmap refused (ENODEV)", "op=mmap,path=a.mov,err=19"), ("msync refused (EBUSY)", "op=msync,path=a.mov,err=16"), ("nothing refused", "")):
            r = verify(D, LG, "--fresh", env={"DYLD_INSERT_LIBRARIES": LIBF, "FAULTS": f} if f else None); print(f"   verify --fresh, {title}:", brief(r), [v[0] for v in vrows(LG)], [e.get("message") for e in r["ev"] if e.get("event") == "log"][:3])
    finally:
        for i in range(6):
            x = sh("hdiutil", "detach", dev)
            if x.returncode == 0: break
            time.sleep(1)
        print("  detached:", x.returncode == 0); os.unlink(img)
