# A copy that was verified once; then something happens to it; "verify" is run again (and "copy --verify").
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
W = newdir("q1_verify_again"); S, D, L = W + "/src", W + "/dst", W + "/log"; rnd = random.Random(1)
for n in ("a.mov", "b.mov", "c.mov", "d.mov", "sub/e.mov", "sub/f.mov"): put(f"{S}/{n}", rnd.randbytes(100_000), 1760000000)
print("copy + verify   :", brief(copy(S, D, L)))
print("now: b.mov is gone from the copy, the folder sub is gone, c.mov is cut to half, d.mov has other content (same size and date)")
os.makedirs(W + "/taken out of the copy"); os.rename(D + "/b.mov", W + "/taken out of the copy/b.mov"); os.rename(D + "/sub", W + "/taken out of the copy/sub"); os.truncate(D + "/c.mov", 50_000)
s = os.stat(D + "/d.mov"); open(D + "/d.mov", "r+b").write(b"\0" * 100_000); os.utime(D + "/d.mov", (s.st_mtime, s.st_mtime))
print("in the copy     :", {k: os.path.getsize(p) for k, p in files(D).items()})
r = verify(D, L); print("verify          :", brief(r)); r2 = tool(["verify", D, "--log", L]); print("verify (text)   : exit", r2["rc"], r2["out"].strip())
r = verify(D, L, "--fresh"); print("verify --fresh  :", brief(r))
