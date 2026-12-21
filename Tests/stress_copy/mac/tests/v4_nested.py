# Another disk is mounted inside the folder that is copied (as below /Volumes, or an image opened inside it); it drops out inside a large file
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
def sh(*a): return subprocess.run(a, capture_output=True, text=True)
t = 1760000000; rnd = random.Random(12); img = f"{APFS}/img/v4_{int(time.time())}.dmg"; [os.unlink(APFS + "/img/" + x) for x in os.listdir(APFS + "/img") if x.startswith("v4_") and x.endswith(".dmg")]; print(sh("hdiutil", "create", "-megabytes", "90", "-type", "UDIF", "-fs", "HFS+", "-volname", "v4inner", "-nospotlight", img).returncode)
def attach(mp):
    r = sh("hdiutil", "attach", "-nobrowse", "-noautofsck", "-mountpoint", mp, img); return [l.split()[0] for l in r.stdout.splitlines() if l.startswith("/dev/")][0]
def detach(dev):
    for i in range(6):
        x = sh("hdiutil", "detach", dev)
        if x.returncode == 0: return True
        time.sleep(1)
    return False
W = newdir("v4_nested", APFS + "/t"); S = W + "/src"; V = newdir("v4_nested_dst"); D, LG = V + "/dst", V + "/log"; inner = S + "/Disk 2"; os.makedirs(inner); put(S + "/Disk 1/a.mov", b"a", t); dev = attach(inner); print("inner disk", dev)
try:
    for n, k in (("01 small.mov", 5000), ("02 big.mov", 40 << 20), ("03 small.mov", 5000), ("Day 1/04.mov", 7000)): put(f"{inner}/{n}", rnd.randbytes(k), t)
    sh("sync"); want = {f"Disk 2/{k}" for k in files(inner)}
    import threading
    def pull():
        big = D + "/Disk 2/02 big.mov.exfatdoctor_partial"; end = time.time() + 40
        while time.time() < end and not (os.path.exists(big) and os.stat(big).st_size >= 24 << 20): time.sleep(0.05)
        x = sh("hdiutil", "detach", "-force", dev); print("   (pulled out while the large file was read:", x.returncode, (x.stdout + x.stderr).strip()[-80:] + ")")
    th = threading.Thread(target=pull); th.start(); r = copy(S, D, LG, env={"DYLD_INSERT_LIBRARIES": LIBF, "FAULTS": "op=pread,path=02 big.mov,err=0,delay=6000,skip=4,count=1"}, timeout=400); th.join(); print("the inner disk drops out inside the large file; run 1", brief(r)); print("   still mounted:", os.path.ismount(inner), "| problems:", problems(LG)); print("   in the copy:", sorted(files(D)), "\n   not in the copy:", sorted(want - set(files(D)))); print("   log:", [l[20:200] for l in open(LG + "/copy.log", encoding="utf-8").read().splitlines() if "GONE" in l or "back" in l]); print("   errors:", errs(LG)[:8])
    r = copy(S, D, LG); print("run 2, the disk still away", brief(r)); print("   problems:", problems(LG))
finally:
    if os.path.ismount(inner): print("detached:", detach(dev))
    else: print("not mounted any more; attached images with my name:", [l for l in sh("hdiutil", "info").stdout.splitlines() if "v4_" in l])
