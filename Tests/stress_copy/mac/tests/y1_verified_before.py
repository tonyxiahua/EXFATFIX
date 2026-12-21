# Version A was copied and verified.  The source got version B, which is copied - but that copy does not arrive whole on the disk
# (the Mac lost its power before everything was written: the list says OK, the file is short).  Then the copy is run again.
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
t = 1760000000; rnd = random.Random(6)
for first in ("verified", "not verified"):
    W = newdir("y1_before"); S, D, LG = W + "/src", W + "/dst", W + "/log"; put(S + "/project.drp", rnd.randbytes(200_000), t); put(S + "/z.mov", b"z", t)
    print("== version A was", first); print("  run 1", brief(copy(S, D, LG, verify=first == "verified"))); B = rnd.randbytes(300_000); put(S + "/project.drp", B, t + 86400 + 7)
    print("  run 2 (version B)", brief(copy(S, D, LG, verify=False))); os.truncate(D + "/project.drp", 65536)
    for i in (3, 4): print("  the copy of B is cut short; run", i, brief(copy(S, D, LG, verify=False)))
    print("     the copy is whole:", open(D + "/project.drp", "rb").read() == B, problems(LG)); print("  run 5, with --verify", brief(copy(S, D, LG))); print("  run 6, with --verify", brief(copy(S, D, LG))); print("     the copy is whole:", open(D + "/project.drp", "rb").read() == B)
