# Two names that are one name for the disk but two for the copier (found by n2_key.py): what happens in a copy, over three runs
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
CS = APFS + "/mnt/apfscs/t"; HX = APFS + "/mnt/hfsx/t"; t = 1760000000
for title, names, src, dst in (("HFS+: old Georgian letters", ("Ⴀ.mov", "ა.mov"), CS, HT), ("APFS: Cyrillic variants", ("ᲀ.mov", "в.mov"), HX, AT)):
    for same in (False, True):
        W = newdir("n6_src", src); S = W + "/src"; V = newdir("n6_dst", dst); D, LG = V + "/dst", W + "/log"; put(f"{S}/{names[0]}", b"the first one", t); put(f"{S}/{names[1]}", b"the second, longer" if not same else b"the other one", t + (0 if same else 1000)); print("==", title, "| same size and date" if same else "| different size and date", "| on the source:", len(files(S)))
        for i in (1, 2, 3): r = copy(S, D, LG); print(f"   run {i}", brief(r)); print("     in the copy:", {k: open(p, "rb").read() for k, p in files(D).items()}, "| lost:", lost(S, D), "| notes:", problems(LG))
