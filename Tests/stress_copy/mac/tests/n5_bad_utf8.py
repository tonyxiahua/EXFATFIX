# A source disk that shows names which are not proper UTF-8 (as a driver does for a UTF-16 name with half of an emoji in it): copied to HFS+ and APFS
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
t = 1760000000
table = {"n01.mov": b"cut emoji \xed\xa0\xbd.mov", "n02.mov": b"latin \xe9t\xe9.mov", "n03.mov": b"latin \xe8t\xe8.mov", "n04.mov": b"good.mov", "dir05": b"folder \xff", "n06.mov": b"\xff\xfe.mov", "n07.mov": b"\xfe\xff.mov", "link08": b"link \xff", "n09.mov": b"x\xed\xa0\xbdtail and a tab\t.mov"}
for base, fs in ((HT, "hfs"), (AT, "apfs")):
    S = newdir("n5_src", AT); W = newdir("n5", base); D, LG = W + "/dst", W + "/log"; T = W + "/table"
    for k in table:
        if k.startswith("dir"): put(f"{S}/{k}/inside.mov", b"inside the folder", t)
        elif k.startswith("link"): os.symlink("n04.mov", f"{S}/{k}")
        else: put(f"{S}/{k}", b"content of " + k.encode(), t)
    open(T, "wb").write(b"".join(k.encode() + b"\t" + v.replace(b"\t", b"\\t") + b"\n" for k, v in table.items() if b"\t" not in v)); env = {"DYLD_INSERT_LIBRARIES": LIBF, "NAME_ROOT": S, "NAME_TABLE": T}
    print("== to", fs)
    for i in (1, 2, 3):
        r = copy(S, D, LG, env=env); print("  run", i, brief(r)); print("     in the copy:", os.listdir(os.fsencode(D))); print("     lost:", lost(S, D))
    print("     problems.tsv (bytes):"); print("        " + "\n        ".join(repr(l) for l in open(LG + "/copy.problems.tsv", "rb").read().split(b"\n")[1:])); print("     manifest, dst names:", [l.split(b"\t")[7] for l in open(LG + "/copy.manifest.tsv", "rb").read().split(b"\n")[1:] if l]); r = verify(D, LG, "--fresh"); print("  verify --fresh", brief(r))
