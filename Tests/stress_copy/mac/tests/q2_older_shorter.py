# A complete, verified copy; then the source file is cut short by a repair (same dates), or is an OLDER file than the one copied.
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
W = newdir("q2_older_shorter"); S, D, L = W + "/src", W + "/dst", W + "/log"; t = 1760000000; rnd = random.Random(2)
put(S + "/cut by a repair.mov", rnd.randbytes(3_000_000), t); put(S + "/cut to one byte.mov", rnd.randbytes(3_000_000), t); put(S + "/older file back.drp", b"the new project, saved on the 9th " * 1000, t); put(S + "/untouched.mov", b"u" * 1000, t)
put(S + "/big cut.mov", rnd.randbytes(1 << 20) * 40, t); good = {k: sha(p) for k, p in files(S).items()}
print("run 1 :", brief(copy(S, D, L)), {k: os.path.getsize(p) for k, p in files(D).items()})
for n, k in (("cut by a repair.mov", 1_048_576), ("cut to one byte.mov", 1), ("big cut.mov", 1 << 20)):
    b = os.stat(S + "/" + n); os.truncate(S + "/" + n, k); os.utime(S + "/" + n, (t, t))
put(S + "/older file back.drp", b"an old project of last year " * 10, t - 300 * 86400)
r = copy(S, D, L); print("run 2 :", brief(r)); print("        ", {k: os.path.getsize(p) for k, p in files(D).items()})
have = {sha(p) for p in files(D).values()}; print("what was complete and verified after run 1 and is nowhere now:", [k for k, h in good.items() if h not in have])
print("problems.tsv:", problems(L), "| errors.tsv:", errs(L), "| log lines of run 2 that name one of the files:", [l for l in open(L + "/copy.log", encoding="utf-8").read().splitlines() if ".mov" in l or ".drp" in l])
