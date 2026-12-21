# The file system names an impossible size for a file (a damaged entry): negative, or far larger than the disk.  (lstat/fstat faked.)
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
LIB3 = HFS + "/fault/libfault3.dylib"; t = 1760000000
for size in (-1, -(1 << 62), 1 << 62, (1 << 63) - 1, 5 << 40):
    W = newdir("z1_sizes"); S, D, LG = W + "/src", W + "/dst", W + "/log"
    for n in ("a.mov", "b damaged.mov", "c.mov", "Folder/d.mov"): put(f"{S}/{n}", n.encode() * 100, t)
    r = copy(S, D, LG, env={"DYLD_INSERT_LIBRARIES": LIB3, "SIZE_PATH": "src/b damaged", "SIZE": str(size)}, timeout=60); print(f"== size {size}:", brief(r)[:700]); print("   in the copy:", sorted(files(D)), "| problems:", problems(LG)); res = LG + "/copy.result.json"; print("   result.json:", open(res).read() if os.path.exists(res) else None)
    r = copy(S, D, LG, env={"DYLD_INSERT_LIBRARIES": LIB3, "SIZE_PATH": "src/b damaged", "SIZE": str(size)}, timeout=60); print("   once more:", brief(r)[:300])
