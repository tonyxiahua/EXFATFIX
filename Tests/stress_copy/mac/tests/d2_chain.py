# Disk A was copied to B with the log folder B/log.  Later B is copied to C in the same way: copy B C --log C/log
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
t = 1760000000
def go(title, stopped_first, tag2="copy"):
    print("==", title); W = newdir("d2_chain"); A, B, C = W + "/A", W + "/B", W + "/C"; rnd = random.Random(3)
    for n in ("1/a.mov", "1/b.mov", "2/c.mov", "2/d.mov"): put(f"{A}/{n}", rnd.randbytes(50_000), t)
    if stopped_first:         # the first copy never got to a file: its source disk was not there / it was stopped at once
        put(B + "/log/copy.manifest.tsv", b"status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\tdst_mtime\tbad_bytes\n", t)
        for n, p in files(A).items(): put(f"{B}/{n}", open(p, "rb").read(), t)
    else:
        r = copy(A, B, B + "/log"); print("  A -> B       :", brief(r))
    put(B + "/3/new since then.mov", rnd.randbytes(50_000), t + 5)
    for i in (1, 2, 3):
        r = copy(B, C, C + "/log", "--tag", tag2); print(f"  B -> C run {i} :", brief(r)); 
        for e in r["ev"]:
            if e.get("event") == "log" and "kept" in str(e.get("message")): print("      ", e["message"])
    print("     lost:", lost(B, C)); print("     in C/log:", sorted(os.listdir(C + "/log"))); print("     files known to the list that the next run reads:", [m[6] for m in manifest(C + "/log", tag2)])
    print("  damage one file in the copy, verify it:"); p = C + "/3/new since then.mov"; s = os.stat(p); f = open(p, "r+b"); f.seek(1000); f.write(b"\0" * 5000); f.close(); os.utime(p, (s.st_mtime, s.st_mtime)); r = verify(C, C + "/log", "--fresh", "--tag", tag2); print("  verify --fresh:", brief(r))
go("the first copy finished", False)
go("the first copy's list is empty", True)
