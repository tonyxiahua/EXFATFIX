# Symlinks with long, odd and changing targets; links and files whose names differ in case only; a link where a folder was
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
for name, base in (("APFS to HFS+", (AT, HT)), ("HFS+ to APFS", (HT, AT))):
    W = newdir("z6_links_src", base[0]); V = newdir("z6_links_dst", base[1]); S, D, LG = W + "/src", V + "/dst", V + "/log"; put(S + "/a.mov", b"a", 1760000000); print("==", name)
    T = {"long": "x" * 250 + "/" + "y" * 250 + "/" + "z" * 250 + "/" + "w" * 270, "newline": "a\nb\tc\\d", "slash at the end": "folder/", "dots": "../../..", "odd": b"caf\xe9 \xff.mov", "nfc": "café.mov", "nfd": "café.mov", "itself": "itself", "space ": " a "}
    for n, x in T.items():
        try: os.symlink(x, (S + "/" + n) if isinstance(x, str) else os.fsencode(S + "/" + n))
        except OSError as e: print("   cannot be made:", n, e)
    for k in (1, 2): print("  run", k, brief(copy(S, D, LG)))
    bad = [n for n in T if os.path.islink(S + "/" + n) and os.readlink(os.fsencode(S + "/" + n)) != (os.readlink(os.fsencode(D + "/" + n)) if os.path.islink(D + "/" + n) else None)]; print("     links:", sum(os.path.islink(S + "/" + n) for n in T), "| longest target", max(len(os.readlink(os.fsencode(S + "/" + n))) for n in T if os.path.islink(S + "/" + n)), "| different in the copy:", bad)
    print("  verify --fresh", brief(verify(D, LG, "--fresh"))); os.unlink(D + "/long"); os.symlink("elsewhere", D + "/long"); print("  a link in the copy points elsewhere; verify --fresh", brief(verify(D, LG, "--fresh")), [(v[0], v[3]) for v in vrows(LG) if v[0] != "OK"])
