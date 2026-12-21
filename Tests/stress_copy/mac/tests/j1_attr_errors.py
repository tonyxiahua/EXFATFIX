# Attributes that cannot be read or stored: what is said, on the first and on later runs
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
t = 1760000000; rnd = random.Random(8)
def go(title, faults, always=False):
    W = newdir("j1_attr"); S, D, LG = W + "/src", W + "/dst", W + "/log"; put(S + "/a film.mov", b"film" * 100, t); xset(S + "/a film.mov", "com.apple.metadata:_kMDItemUserTags", b"bplist00 red"); put(S + "/old font", b"", t); xset(S + "/old font", "com.apple.ResourceFork", rnd.randbytes(60_000)); put(S + "/z.mov", b"z", t); xset(S + "/z.mov", "user.z", b"z")
    env = {"DYLD_INSERT_LIBRARIES": LIBF, "FAULTS": faults}; print("==", title)
    for i in (1, 2, 3): r = copy(S, D, LG, env=env if always or i == 1 else None); print("  run", i, brief(r)); print("     problems.tsv:", problems(LG), "| attributes in the copy:", {k: {a: len(xget(p, a)) for a in xlist(p)} for k, p in files(D).items()})
    r = verify(D, LG, "--fresh"); print("  verify --fresh", brief(r))
go("the resource fork (all of that file's content) cannot be read in run 1 (EIO)", "op=getxattr,path=old font#com.apple.ResourceFork,err=5")
go("the list of attributes cannot be read in run 1 (EIO)", "op=listxattr,path=src/a film.mov,err=5")
go("an attribute cannot be stored in run 1 (ENOSPC)", "op=setxattr,path=old font,err=28")
go("an attribute cannot be read: ERANGE once (it grew meanwhile)", "op=getxattr,path=a film.mov#com.apple.metadata,err=34,count=1")
