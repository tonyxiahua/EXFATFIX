# On an ordinary (not case-sensitive) source the person only changes the case of some names between the runs, and edits one of the files
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
t = 1760000000
for base in (HT, AT):
    W = newdir("e2_rename", base); S, D, LG = W + "/src", W + "/dst", W + "/log"
    for n in ("notes.txt", "clip.mov", "day 1/a.mov", "day 1/b.mov", "day 1/script.txt", "other.mov"): put(f"{S}/{n}", b"version 1 of " + n.encode(), t)
    print("==", "HFS+" if base == HT else "APFS"); print("  run 1", brief(copy(S, D, LG)))
    os.rename(S + "/notes.txt", S + "/Notes.txt"); os.rename(S + "/clip.mov", S + "/CLIP.MOV"); os.rename(S + "/day 1", S + "/Day 1"); put(S + "/Notes.txt", b"version 2 of the notes", t + 100); put(S + "/Day 1/script.txt", b"version 2 of the script", t + 100)
    print("  the person renames notes.txt to Notes.txt, clip.mov to CLIP.MOV, the folder day 1 to Day 1, and edits Notes.txt and script.txt")
    for i in (2, 3, 4): r = copy(S, D, LG); print(f"  run {i}", brief(r)); print("     not OK:", [(v[0], v[3], "line " + v[4]) for v in vrows(LG) if v[0] != "OK"], "| notes:", problems(LG))
    print("  files on the source:", len(files(S)), "| every one of them right in the copy:", all(os.path.exists(f"{D}/{k}") and sha(f"{D}/{k}") == sha(p) for k, p in files(S).items()), "| in the copy:", sorted(files(D))); r = verify(D, LG, "--fresh"); print("  verify --fresh", brief(r), [(v[0], v[3]) for v in vrows(LG) if v[0] != "OK"])
