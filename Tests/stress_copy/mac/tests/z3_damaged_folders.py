# What a damaged folder looks like through the Mac's file system: the same name twice in one folder; a folder that lies within itself
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
which = sys.argv[1:]
def want(n): return not which or n in which
t = 1760000000
if want("twice"):
    for title, d2, t2 in (("different size and date", b"the second file, longer" * 50, t + 777), ("same size and date", b"the other one" * 50, t)):
        W = newdir("z3_twice"); S, D, LG = W + "/src", W + "/dst", W + "/log"; put(S + "/Day/C0001 (first).MP4", b"the first one" * 50, t); put(S + "/Day/C0001 (second).MP4", d2, t2); put(S + "/Day/C0002.MP4", b"another" * 9, t)
        tab = put(W + "/table.tsv", b"C0001 (second).MP4\tC0001.MP4\nC0001 (first).MP4\tC0001.MP4\n"); E = dict(DYLD_INSERT_LIBRARIES=LIBF, NAME_ROOT=S, NAME_TABLE=tab, FSTYPE_PATH=S, FSTYPE_NAME="exfat")
        print("== the folder lists C0001.MP4 twice, every look by name finds the first one;", title)
        for k in (1, 2, 3): print("  run", k, brief(copy(S, D, LG, env=E))); print("     in the copy:", {n: open(p, "rb").read(13) for n, p in files(D).items()}, "| nowhere in the copy:", lost(S, D), "| notes:", problems(LG))
        print("  verify --fresh", brief(verify(D, LG, "--fresh"))); print("     list:", [(m[0], m[4], m[6], m[7]) for m in manifest(LG)])
if want("loop"):
    for title, name, size in (("short name", "loop", 100_000), ("long name", "A folder of the second shooting day", 100_000)):
        W = newdir("z3_loop"); S, D, LG = W + "/src", W + "/dst", W + "/log"; put(S + "/Day 1/a.mov", b"a" * size, t); put(S + "/Day 1/b.mov", b"b" * size, t); put(S + "/Day 2/c.mov", b"c" * size, t); os.symlink("..", S + "/Day 1/" + name)
        print("== 'Day 1' holds a folder that is the top of the disk again (", title, "); the source has 3 files, 300 KB")
        for k in (1, 2):
            r = copy(S, D, LG, env=dict(DYLD_INSERT_LIBRARIES=HFS + "/fault/libloop.dylib", FOLLOW=name), timeout=100); f = files(D); print("  run", k, "%.1f s" % r["secs"], brief(r)); print("     files in the copy:", len(f), "| bytes:", sum(os.path.getsize(p) for p in f.values()), "| deepest:", max(x.count("/") for x in f), "| problems:", [(p[0], p[1], len(p[2])) for p in problems(LG)][:4], "of", len(problems(LG)))
if want("case"):
    W = newdir("z3_case"); S, D, LG = W + "/src", W + "/dst", W + "/log"; put(S + "/Day/real one", b"the first one" * 50, t); put(S + "/Day/real two", b"the second file, longer" * 50, t + 777)
    tab = put(W + "/table.tsv", b"real two\tCLIP.MOV\nreal one\tclip.mov\nreal one\tCLIP.MOV\n"); E = dict(DYLD_INSERT_LIBRARIES=LIBF, NAME_ROOT=S, NAME_TABLE=tab, FSTYPE_PATH=S, FSTYPE_NAME="exfat")
    print("== the folder lists clip.mov and CLIP.MOV, the file system (exFAT knows no difference) finds the first one for both")
    for k in (1, 2): print("  run", k, brief(copy(S, D, LG, env=E))); print("     in the copy:", {n: open(p, "rb").read(13) for n, p in files(D).items()}, "| nowhere in the copy:", lost(S, D), "| notes:", problems(LG))
    print("     list:", [(m[0], m[4], m[6], m[7]) for m in manifest(LG)][:4])
