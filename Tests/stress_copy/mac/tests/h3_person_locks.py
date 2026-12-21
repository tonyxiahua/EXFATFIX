# The person locks things in the copy (Finder: "Locked") to keep them as they are; then the source changes and the copy is run again
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
t = 1760000000
for base in (HT, AT):
    W = newdir("h3_locks", base); S, D, LG = W + "/src", W + "/dst", W + "/log"
    for n in ("final cut.drp", "Day 1/a.mov", "Day 2/b.mov", "edited.drp"): put(f"{S}/{n}", b"version 1 of " + n.encode(), t)
    print("==", "HFS+" if base == HT else "APFS", "run 1", brief(copy(S, D, LG)))
    os.chflags(D + "/final cut.drp", 2); os.chflags(D + "/Day 1", 2); put(D + "/edited.drp", b"the person's own version", t + 50); os.chflags(D + "/edited.drp", 2)
    put(S + "/final cut.drp", b"version 2, made by mistake", t + 100); put(S + "/Day 1/new.mov", b"new", t); put(S + "/edited.drp", b"version 2 of edited", t + 100)
    r = copy(S, D, LG); print("   the person locks 'final cut.drp' and the folder 'Day 1' in the copy, edits and locks 'edited.drp'; the source changes; run 2", brief(r)); print("   in the copy:", {k: (open(p, "rb").read(), "locked" if os.lstat(p).st_flags & 2 else "not locked") for k, p in files(D).items()}); print("   folder Day 1:", "locked" if os.lstat(D + "/Day 1").st_flags & 2 else "not locked", "| notes:", problems(LG)); r = verify(D, LG, "--fresh"); print("   verify --fresh", brief(r))
    for r_, ds, fs in os.walk(D):
        for x in ds + fs: os.chflags(os.path.join(r_, x), 0)
