# Odd places: a folder named like the Trash copy, the source inside the destination, the log folder inside the destination, names like the copier's own
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
which = sys.argv[1:]; t = 1760000000
def want(n): return not which or n in which
def show(S, D, L): print("     lost:", lost(S, D), "| in the copy:", list(files(D))); print("     problems.tsv:", problems(L))
if want("trash"):
    print("== the source has a folder named like the Trash copy, and a Trash"); W = newdir("d1_trash"); S, D, L = W + "/src", W + "/dst", W + "/log"; TN = "原盘废纸篓里的文件"
    put(f"{S}/{TN}/501/old film.mov", b"from an earlier rescue, old film", t); put(f"{S}/.Trashes/501/old film.mov", b"thrown away last week, OLD FILM", t); put(f"{S}/{TN}/501/only here.mov", b"only here", t); put(f"{S}/.Trashes/501/only in the trash.mov", b"only in the trash", t); put(f"{S}/{TN}/501/same size.mov", b"AAAAAAAA", t); put(f"{S}/.Trashes/501/same size.mov", b"BBBBBBBB", t)
    for i in (1, 2, 3): r = copy(S, D, L); print("  run", i, brief(r)); show(S, D, L)
if want("inside"):
    print("== the source lies inside the destination (copy X/Backup X)"); W = newdir("d1_inside"); D, L = W + "/disk", W + "/log"; S = D + "/Backup"; put(S + "/Backup/film.mov", b"the film in the inner folder", t); put(S + "/notes.txt", b"notes", t); put(S + "/film.mov", b"the film in the outer folder", t); put(D + "/film.mov", b"another film beside", t)
    before = tree(S); print("  source before:", {k: v["c"] for k, v in before.items()})
    for i in (1, 2): r = copy(S, D, L); print("  run", i, brief(r)); after = tree(S); print("     the source now:", {k: v["c"] for k, v in after.items()}); print("     changed in the source:", [k for k in set(before) | set(after) if before.get(k) != after.get(k)])
    print("     problems:", problems(L))
if want("loginside"):
    print("== the log folder lies inside the destination, and the source has a folder of that name"); W = newdir("d1_loginside"); S, D = W + "/src", W + "/dst"; L = D + "/log"; put(S + "/log/copy.manifest.tsv", b"an old list", t); put(S + "/log/copy.log", b"an old log", t); put(S + "/a.mov", b"a", t); put(S + "/z.mov", b"z", t)
    for i in (1, 2, 3): r = copy(S, D, L); print("  run", i, brief(r)); print("     in the copy:", list(files(D))); print("     lost:", lost(S, D)); print("     log/copy.manifest.tsv begins:", open(D + "/log/copy.manifest.tsv", "rb").read(60) if os.path.exists(D + "/log/copy.manifest.tsv") else "none")
if want("partials"):
    print("== names like the copier's own"); W = newdir("d1_partials"); S, D, L = W + "/src", W + "/dst", W + "/log"; big = b"".join(hashlib.sha256(b"%d" % i).digest() for i in range(1 << 20)) + b"tail"      # 32 MiB + 4
    put(S + "/a.mov", b"the film", t); put(S + "/a.mov.exfatdoctor_partial", b"a file that only has such a name", t); put(S + "/a.mov.exfatdoctor_partial.exfatdoctor_partial", b"and another one", t)
    put(S + "/big.mov", big, t); put(S + "/big.mov.exfatdoctor_partial", big[:1000], t); put(S + "/b (原来就在这里的 1).mov", b"looks like a kept one", t); put(S + "/b.mov", b"b", t); put(S + "/c (exfat-dup-2).mov", b"looks like a renamed one", t); put(S + "/c.mov", b"c", t)
    put(D + "/b.mov", b"something else was there", t - 9); put(D + "/a.mov.exfatdoctor_partial", b"and this was in the copy before", t - 9)
    for i in (1, 2, 3): r = copy(S, D, L); print("  run", i, brief(r)); show(S, D, L)
    print("     what was in the destination before is still there:", {x: any(open(p, "rb").read(40) == x for p in files(D).values()) for x in (b"something else was there", b"and this was in the copy before")}); r = verify(D, L, "--fresh"); print("  verify --fresh", brief(r))
