# The person works in the copy between the runs: moves, renames, locks, replaces; the source changes as well
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
which = sys.argv[1:]; t = 1760000000
def want(n): return not which or n in which
def show(S, D, LG, r, i): print("  run", i, brief(r)); print("     in the copy:", {k: (open(p, "rb").read(40) if os.path.isfile(p) else "link to " + os.readlink(p)) for k, p in files(D).items()}); print("     notes:", problems(LG), "| lost:", lost(S, D))
for ver in (True, False):
    if want("locks"):
        print("== locks;", "verified" if ver else "not verified"); W = newdir("h2_locks"); S, D, LG = W + "/src", W + "/dst", W + "/log"; put(S + "/F/one.mov", b"one, version 1", t); put(S + "/F/sub/two.mov", b"two", t); put(S + "/L.mov", b"locked, version 1", t); put(S + "/plain.mov", b"plain, version 1", t)
        os.chflags(S + "/L.mov", 2); os.chflags(S + "/F", 2); os.chflags(S + "/F/one.mov", 2); print("  run 1", brief(copy(S, D, LG, verify=ver)), {k: os.lstat(D + "/" + k).st_flags & 2 for k in ("F", "F/one.mov", "L.mov", "plain.mov")})
        os.chflags(S + "/F", 0); os.chflags(S + "/F/one.mov", 0); os.chflags(S + "/L.mov", 0); put(S + "/F/one.mov", b"one, version 2 ", t + 100); put(S + "/F/new.mov", b"new in a locked folder", t); put(S + "/L.mov", b"locked, version 2 ", t + 100); os.chflags(S + "/L.mov", 2); os.chflags(S + "/F", 2); os.chflags(S + "/F/one.mov", 2)
        put(S + "/plain.mov", b"plain, version 2 ", t + 100); put(S + "/person/a.mov", b"a", t); os.chflags(D + "/plain.mov", 2); r = copy(S, D, LG, verify=ver); show(S, D, LG, r, "2 (changed on the source; the person has locked plain.mov in the copy)"); print("     locks:", {k: os.lstat(D + "/" + k).st_flags & 2 for k in ("F", "F/one.mov", "F/new.mov", "L.mov", "plain.mov")}); r = copy(S, D, LG, verify=ver); print("  run 3", brief(r))
    if want("moves"):
        print("== moves;", "verified" if ver else "not verified"); W = newdir("h2_moves"); S, D, LG = W + "/src", W + "/dst", W + "/log"
        for n in ("A/1.mov", "A/2.mov", "B/1.mov", "B/3.mov", "C/4.mov", "x.mov", "y.mov", "E/5.mov"): put(f"{S}/{n}", b"source " + n.encode(), t)
        print("  run 1", brief(copy(S, D, LG, verify=ver))); os.rename(D + "/A", D + "/A sorted"); os.rename(D + "/B/3.mov", D + "/C/3.mov"); os.rename(D + "/x.mov", D + "/tmp"); os.rename(D + "/y.mov", D + "/x.mov"); os.rename(D + "/tmp", D + "/y.mov")
        os.rename(D + "/C/4.mov", D + "/moved away 4.mov"); os.makedirs(D + "/C/4.mov"); put(D + "/C/4.mov/inside.txt", b"the person's"); os.rename(D + "/E", W + "/E on another disk"); os.symlink(W + "/E on another disk", D + "/E")
        print("  the person renames A, moves B/3 to C, swaps x and y, puts a folder where C/4.mov was, moves E to another disk and leaves a link")
        for i in (2, 3): show(S, D, LG, copy(S, D, LG, verify=ver), i)
        print("     E on the other disk:", list(files(W + "/E on another disk"))); r = verify(D, LG, "--fresh"); print("  verify --fresh", brief(r))
if want("places"):
    print("== the copy is moved; one log folder for two backup disks"); W = newdir("h2_places"); S, D, LG = W + "/src", W + "/dst", W + "/log"
    for i in range(5): put(f"{S}/{i}.mov", b"%d" % i * 1000, t)
    print("  run 1", brief(copy(S, D, LG))); os.rename(D, W + "/Moved"); M = W + "/Moved"; print("  moved; verify there", brief(verify(M, LG))); print("  copy there", brief(copy(S, M, LG))); print("  verify at the old place", brief(verify(D, LG)))
    D2 = newdir("h2_places2", AT) + "/dst"; print("  copy to a second disk", brief(copy(S, D2, LG))); s = os.stat(M + "/2.mov"); open(M + "/2.mov", "r+b").write(b"broken"); os.utime(M + "/2.mov", (s.st_mtime, s.st_mtime)); print("  2.mov in the first copy is damaged; copy to the first disk again", brief(copy(S, M, LG))); print("  and once more", brief(copy(S, M, LG))); print("     2.mov is right:", open(M + "/2.mov", "rb").read() == b"2" * 1000); print("  a wrong folder is verified", brief(verify(S + "/..", LG)))
