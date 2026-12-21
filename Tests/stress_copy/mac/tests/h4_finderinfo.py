# Finder information (type, label colour, invisible, custom icon) on files, folders and links, HFS+ <-> APFS
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
t = 1760000000; FI = "com.apple.FinderInfo"
def fi(kind=b"\0" * 8, flags=0): return (kind + flags.to_bytes(2, "big")).ljust(32, b"\0")
for a, b in ((HT, AT), (AT, HT)):
    W = newdir("h4_fi", a); S = W + "/src"; V = newdir("h4_fi_dst", b); D, LG = V + "/dst", V + "/log"
    for n, v in (("type.txt", fi(b"TEXTttxt")), ("red label.mov", fi(flags=0x000C)), ("invisible.mov", fi(flags=0x4000)), ("Folder/Icon\r", fi(b"icon" + b"MACS", 0x4000)), ("alias", fi(b"alisMACS", 0x8000)), ("stationery", fi(flags=0x0800))): put(f"{S}/{n}", n.encode(), t); x = xset(f"{S}/{n}", FI, v); xset(f"{S}/{n}", "com.apple.ResourceFork", b"fork of " + n.encode()); os.utime(f"{S}/{n}", (t, t)); assert x == "ok", x
    xset(S + "/Folder", FI, fi(flags=0x0400)); os.symlink("type.txt", S + "/link"); print("== ", "HFS+ -> APFS" if a == HT else "APFS -> HFS+", "| on a link:", xset(S + "/link", FI, fi(b"slnkrhap")))
    for i in (1, 2): print("   run", i, brief(copy(S, D, LG)))
    x, y = tree(S), tree(D); print("   different:", [(k, {f: (x[k][f], y[k][f]) for f in ("c", "m", "b", "fl", "x") if x[k][f] != y[k][f]}) for k in x if k not in y or any(x[k][f] != y[k][f] for f in ("c", "m", "b", "fl", "x"))], "| notes:", problems(LG))
