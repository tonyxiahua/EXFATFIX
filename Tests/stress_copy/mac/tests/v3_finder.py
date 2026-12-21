# The copy is only looked at in the Finder (it rewrites .DS_Store), or a verified file in it is emptied / cut by something that went wrong
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
which = sys.argv[1:]; t = 1760000000; rnd = random.Random(4)
def want(n): return not which or n in which
if want("finder"):
    for ver in (False, True):
        print("== .DS_Store rewritten in the copy between the runs;", "first run verified" if ver else "first run not verified"); W = newdir("v3_finder"); S, D, LG = W + "/src", W + "/dst", W + "/log"
        for d in ("", "/day 1", "/day 2"): put(S + d + "/.DS_Store", b"\0\0\0\1Bud1" + rnd.randbytes(6140), t); put(S + d + "/a.mov", b"film" + d.encode(), t)
        print("   run 1", brief(copy(S, D, LG, verify=ver)))
        def finder():
            for d in ("", "/day 1", "/day 2"): open(D + d + "/.DS_Store", "wb").write(b"\0\0\0\1Bud1" + rnd.randbytes(8188))
        finder(); r = verify(D, LG); print("   the person looks at the copy in the Finder; verify", brief(r), [v[0::3] for v in vrows(LG) if v[0] != "OK"]); r = verify(D, LG, "--fresh"); print("   verify --fresh", brief(r), sorted({(v[0], v[3]) for v in vrows(LG) if v[0] != "OK"}))
        for i in (2, 3): r = copy(S, D, LG); print(f"   run {i} (copy --verify)", brief(r)); print("     notes:", problems(LG)); finder()
        print("     in the copy:", sorted(files(D)))
if want("emptied"):
    print("== a verified copy that is emptied, cut or filled with zeros afterwards (an app that crashed while saving, a repair program)"); W = newdir("v3_emptied"); S, D, LG = W + "/src", W + "/dst", W + "/log"
    for n in ("emptied.drp", "cut.mov", "zeros.mov", "gone.mov", "fine.mov"): put(f"{S}/{n}", rnd.randbytes(100_000), t)
    print("   run 1 (verified)", brief(copy(S, D, LG))); open(D + "/emptied.drp", "wb").close(); os.truncate(D + "/cut.mov", 4096); open(D + "/zeros.mov", "wb").write(bytes(100_000)); os.unlink(D + "/gone.mov")
    for a in ((), ("--verify",)): r = copy(S, D, LG, verify=bool(a)); print("   copy", *a, brief(r)); print("     notes:", problems(LG)); print("     wrong in the copy:", [k for k in files(S) if not os.path.exists(f"{D}/{k}") or sha(f"{S}/{k}") != sha(f"{D}/{k}")])
    r = verify(D, LG, "--fresh"); print("   verify --fresh", brief(r)); r = copy(S, D, LG); print("   copy --verify", brief(r)); print("     wrong in the copy:", [k for k in files(S) if sha(f"{S}/{k}") != sha(f"{D}/{k}")], sorted(files(D)))
