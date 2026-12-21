# An image sequence (all frames have the same size) is copied, rendered again on the source some hours later (files written anew), and copied again
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
import math
def go(title, base, n, again, speed1=2.37, speed2=2.91):
    W = newdir("u1_frames", base); S, D, LG = W + "/src", W + "/dst", W + "/log"; t0 = 1760000000
    def render(version, start, speed):
        for i in range(n):
            p = f"{S}/shot 12/frame_{i:05d}.dpx"
            if os.path.exists(p): os.unlink(p)                                     # my own test file: written anew, as a renderer does
            put(p, (b"SDPX version %d frame %05d " % (version, i)).ljust(3000, b".")); x = start + i * speed; settimes(p, x, x + 0.4)         # created, and finished 0.4 s later
    render(1, t0, speed1); print("==", title); print("  run 1 (first render)             :", brief(copy(S, D, LG)))
    render(2, t0 + again, speed2); r = copy(S, D, LG); print(f"  run 2 (rendered again, {again / 3600:.2f} h on) :", brief(r))
    old = [os.path.basename(p) for k, p in files(D).items() if b"version 1" in open(p, "rb").read(40)]; print("     frames in the copy that are still the old render:", len(old), old[:8]); r = verify(D, LG, "--fresh"); print("  verify --fresh                   :", brief(r)); print("     notes:", problems(LG)[:5]); r = copy(S, D, LG); print("  run 3                            :", brief(r))
go("4000 frames, rendered twice", HT, 4000, 5 * 3600 + 1234)
go("a file of fixed size that is written anew every hour", HT, 1, 3600, 1, 1)
