# What happens on later runs when names collide, change their type, or the person touched the copy
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
which = sys.argv[1:]
def want(n): return not which or n in which
CS = APFS + "/mnt/apfscs"; t = 1760000000
def state(S, D, L):
    print("     lost:", [ascii(x) for x in lost(S, D)], "| in the copy:", [ascii(k) for k in files(D)]); print("     problems.tsv:", [ascii(p) for p in problems(L)])
def three(S, D, L, n=3, extra=()):
    for i in range(1, n + 1): print("  run", i, brief(copy(S, D, L, *extra)))

if want("case"):         # names that differ in case only (a case-sensitive disk), then one is added / taken away between the runs
    for same in (False, True):
        S = newdir("e1_case", CS); W = newdir("e1_case"); D, L = W + "/dst", W + "/log"; put(S + "/clip.mov", b"content of small-letter clip", t)
        print("== a name that differs only in case comes in later;", "same size and date" if same else "other size and date"); print("  run 1", brief(copy(S, D, L)))
        put(S + "/CLIP.mov", b"CONTENT OF BIG-LETTER CLIP  " if same else b"CONTENT OF BIG-LETTER CLIP, longer", t if same else t + 500)
        for i in (2, 3): print("  run", i, brief(copy(S, D, L)))
        state(S, D, L); r = verify(D, L, "--fresh"); print("  verify --fresh", brief(r)); print("    manifest:", [(m[0], m[6], m[7]) for m in manifest(L)]); print("    verify list:", [(v[0], v[3], v[4]) for v in vrows(L) if v[0] != "OK"])
        print("  run 4", brief(copy(S, D, L)))
        # now the big-letter one goes away from the source
        os.makedirs(S + "/../e1_gone", exist_ok=True); gone = sha(S + "/CLIP.mov"); k = len(os.listdir(CS + "/e1_gone")); os.rename(S + "/CLIP.mov", f"{CS}/e1_gone/CLIP_{k}.mov")
        print("  the big-letter one is deleted from the source"); print("  run 5", brief(copy(S, D, L))); state(S, D, L); print("    the deleted one's copy is still there:", any(sha(p) == gone for p in files(D).values())); r = verify(D, L, "--fresh"); print("  verify --fresh", brief(r))

if want("casefolder"):   # the same with folders: the files inside have the same names, sizes and dates
    S = newdir("e1_casefolder", CS); W = newdir("e1_casefolder"); D, L = W + "/dst", W + "/log"; put(S + "/Card/C0001.MP4", b"card ONE " * 100, t); put(S + "/Card/index.xml", b"<index of card ONE>", t)
    put(S + "/card/C0001.MP4", b"card two " * 100, t); put(S + "/card/index.xml", b"<index of card two>", t)
    print("== two folders that differ in case only, files inside with the same name, size and date"); three(S, D, L, 2); state(S, D, L)
    os.makedirs(CS + "/e1_gone", exist_ok=True); g = {k: sha(p) for k, p in files(S + "/Card").items()}; os.rename(S + "/Card", f"{CS}/e1_gone/Card_{len(os.listdir(CS + '/e1_gone'))}"); print("  folder Card is deleted from the source")
    print("  run 3", brief(copy(S, D, L))); state(S, D, L); have = {sha(p) for p in files(D).values()}; print("    what was copied from Card and is nowhere now:", [k for k, h in g.items() if h not in have], "| what the copy holds under Card:", {k: open(p, "rb").read(9) for k, p in files(D).items()})

if want("type"):         # a file becomes a folder, a folder becomes a file, a file a link, a link a file
    W = newdir("e1_type"); S, D, L = W + "/src", W + "/dst", W + "/log"; put(S + "/a", b"a was a file", t); put(S + "/b/inside.mov", b"b was a folder", t); put(S + "/c", b"c was a file", t); os.symlink("a", S + "/d"); put(S + "/e.mov", b"e", t)
    print("== types change between the runs"); print("  run 1", brief(copy(S, D, L))); G = W + "/gone"; os.makedirs(G)
    for n in "abcd": os.rename(S + "/" + n, G + "/" + n)
    put(S + "/a/inside.mov", b"a is a folder now", t); put(S + "/b", b"b is a file now", t); os.symlink("e.mov", S + "/c"); put(S + "/d", b"d is a file now", t)
    for i in (2, 3): print("  run", i, brief(copy(S, D, L)))
    state(S, D, L); r = verify(D, L, "--fresh"); print("  verify --fresh", brief(r)); print("    not OK:", [(v[0], v[3]) for v in vrows(L) if v[0] != "OK"]); print("  run 4", brief(copy(S, D, L))); r = verify(D, L, "--fresh"); print("  verify --fresh", brief(r))

if want("link"):         # the person changes a link in the copy; then runs again
    W = newdir("e1_link"); S, D, L = W + "/src", W + "/dst", W + "/log"; put(S + "/a.mov", b"a", t); os.symlink("a.mov", S + "/shortcut"); os.symlink("a.mov", S + "/shortcut2"); os.symlink("/nowhere/at/all", S + "/broken"); os.makedirs(S + "/folder"); os.symlink("folder", S + "/to a folder"); os.symlink(S, S + "/to the source"); os.symlink("/Volumes", S + "/to Volumes")
    print("== links"); print("  run 1", brief(copy(S, D, L))); print("    links in the copy:", {n: os.readlink(D + "/" + n) for n in os.listdir(D) if os.path.islink(D + "/" + n)})
    os.unlink(D + "/shortcut"); os.symlink("/Users/me/my new edit of the film", D + "/shortcut"); os.unlink(D + "/shortcut2"); put(D + "/shortcut2", b"the person put a file here")
    print("  the person pointed 'shortcut' in the copy to another place and put a file in the place of 'shortcut2'"); print("  run 2", brief(copy(S, D, L))); print("    in the copy:", {n: os.readlink(D + "/" + n) if os.path.islink(D + "/" + n) else "file" for n in sorted(os.listdir(D))}); print("     problems.tsv:", problems(L), errs(L))
