# Dates outside of what HFS+ can store; several runs, with the disk detached and attached in between (then HFS+ shows what it really stored)
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
which = sys.argv[1:]; t = 1760000000
def want(n): return not which or n in which
IMG = APFS + "/img/dates.sparseimage"; MP = APFS + "/mnt/dates"
def sh(*a): return subprocess.run(a, capture_output=True, text=True)
def attach():
    os.makedirs(MP, exist_ok=True); r = sh("hdiutil", "attach", "-nobrowse", "-noautofsck", "-mountpoint", MP, IMG); d = [l.split()[0] for l in r.stdout.splitlines() if l.startswith("/dev/")]; assert d, r; return d[0]
def detach(dev):
    for i in range(5):
        r = sh("hdiutil", "detach", dev)
        if r.returncode == 0: return
        time.sleep(1)
    print("  could not detach", r)
dates = {"1901": -2177452800, "1960": -315619200, "1969-12-31": -86400, "1970 (0)": 0, "1980": 315532800, "2025": t, "2039": 2177452800, "2040-02-06 06:28:15": 2212122495, "2040-02-07": 2212200000, "2050": 2524608000, "2105": 4260211200, "2200": 7258118400}
def mk(S):
    for n, d in dates.items(): put(f"{S}/{n}.mov", n.encode() * 50); settimes(f"{S}/{n}.mov", d, d)
    for n, d in dates.items(): put(f"{S}/created {n}.mov", n.encode() * 60); settimes(f"{S}/created {n}.mov", d, t)
    for n, d in dates.items(): put(f"{S}/folder {n}/x.mov", n.encode() * 70, t); settimes(f"{S}/folder {n}", d, d)
def show(S, D):
    a, b = tree(S), tree(D); print("     dates not as on the source:", [(k, "m %+d" % (b[k]["m"] - a[k]["m"]) if b[k]["m"] != a[k]["m"] else "", "b %+d" % (b[k]["b"] - a[k]["b"]) if b[k]["b"] != a[k]["b"] else "") for k in a if k in b and (a[k]["m"], a[k]["b"]) != (b[k]["m"], b[k]["b"])])
if want("runs"):
    if not os.path.exists(IMG): print(sh("hdiutil", "create", "-size", "200m", "-type", "SPARSE", "-fs", "HFS+J", "-volname", "dates", "-nospotlight", IMG).stdout.strip()[-80:])
    dev = attach(); W = newdir("g1_dates", AT); S, L = W + "/src", W + "/log"; D = newdir("dst", MP); mk(S)
    try:
        for i in (1, 2, 3, 4):
            r = copy(S, D, L); print("run", i, brief(r))
            if i == 1: show(S, D); print("     problems.tsv:", [(a, b, c) for a, b, c in problems(L)])
            if i in (1, 3): detach(dev); dev = attach(); print("  (disk detached and attached)"); show(S, D)
        r = verify(D, L, "--fresh"); print("verify --fresh", brief(r)); print("     lost:", lost(S, D), "files in the copy:", len(files(D)))
    finally: detach(dev)
if want("edit"):
    print("== a file dated 2050 whose copy the person has edited (same length), then the source gets a newer version"); W = newdir("g1_edit"); S, D, L = W + "/src", W + "/dst", W + "/log"
    for n, d in (("camera clock set to 2050.xml", 2524608000), ("ordinary.xml", t)): put(f"{S}/{n}", b"<title>first draft</title>"); settimes(f"{S}/{n}", d, d)
    print("  run 1", brief(copy(S, D, L, verify=False)))
    for n in files(D): put(f"{D}/{n}", b"<title>MY OWN TEXT</title>")
    for n, d in (("camera clock set to 2050.xml", 2524608000), ("ordinary.xml", t)): put(f"{S}/{n}", b"<title>newer version, from the source</title>"); settimes(f"{S}/{n}", d + 60, d + 60)
    print("  run 2", brief(copy(S, D, L, verify=False))); print("     in the copy:", {k: open(p, "rb").read() for k, p in files(D).items()}); print("     problems:", problems(L))
if want("same"):
    print("== same size and the same modification date, but another file (other content, other creation date, other inode)"); W = newdir("g1_same"); S, D, L = W + "/src", W + "/dst", W + "/log"
    put(S + "/take.mov", b"take ONE"); settimes(S + "/take.mov", t - 5000, t); put(S + "/other.mov", b"o", t); print("  run 1", brief(copy(S, D, L))); os.rename(S + "/take.mov", W + "/take.mov (old)"); put(S + "/take.mov", b"take TWO"); settimes(S + "/take.mov", t - 10, t)
    for i in (2, 3): print("  run", i, brief(copy(S, D, L))); 
    print("     source:", open(S + "/take.mov").read(), "| copy:", {k: open(p).read() for k, p in files(D).items()}, problems(L))
