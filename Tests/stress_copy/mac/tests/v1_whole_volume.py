# The source is a whole volume (its mount point), with the system's own folders, a Trash that cannot be listed, compressed files
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
t = 1760000000; rnd = random.Random(21)
def fill(top):
    put(top + "/film/A001.mov", rnd.randbytes(400_000), t); put(top + "/film/notes.txt", b"hello " * 5000, t); put(top + "/Icon\r", b"", t); put(top + "/.VolumeIcon.icns", b"icon", t); put(top + "/.hidden file", b"h", t)
    for p, b in (("/.fseventsd/0001", b"log"), ("/.Spotlight-V100/x", b"index"), ("/film/.Spotlight-V100/x", b"not at the top"), ("/film/.fseventsd/z", b"not at the top either"), ("/.TemporaryItems/y", b"tmp"), ("/.DocumentRevisions-V100/q", b"rev"), ("/System Volume Information/w", b"win")):
        try: put(top + p, b, t)
        except OSError as e: print("   (macOS does not let me make", p, e.strerror + ")")
    put(top + "/.Trashes/501/thrown away.mov", b"thrown away", t); put(top + "/.Trashes/.DS_Store", b"ds", t)
    subprocess.run(["/usr/bin/ditto", "--hfsCompression", top + "/film/notes.txt", top + "/film/compressed.txt"], check=True); print("   compressed flag:", hex(os.lstat(top + "/film/compressed.txt").st_flags))
which = sys.argv[1:]
for name, to in (("hfs", "apfs"), ("apfs", "hfsx"), ("apfscs", "hfs"), ("hfsx", "apfscs")):
    if which and name not in which: continue
    top = f"{APFS}/mnt/{name}"; print(f"== whole volume {name} -> a folder on {to}")
    if not os.path.exists(top + "/film/compressed.txt"): fill(top)
    print("   at the top:", sorted(os.listdir(top)))
    W = newdir("v1_" + name, f"{APFS}/mnt/{to}/t"); D, LG = W + "/dst", W + "/log"
    skip = ["--skip", "t"] if os.path.exists(top + "/t") else []
    for i, m in ((1, 0o333), (2, 0o333), (3, 0o755)):
        os.chmod(top + "/.Trashes", m); r = copy(top, D, LG, *skip); print(f"   run {i}, .Trashes mode {m:o}:", brief(r)); print("      in the copy:", sorted(files(D))); print("      problems:", problems(LG), "| skipped:", sorted({(e[0], e[3]) for e in errs(LG) if e[0].startswith("skip")}))
    r = verify(D, LG, "--fresh"); print("   verify --fresh", brief(r)); a, b = top + "/film/compressed.txt", D + "/film/compressed.txt"; print("      compressed file equal:", open(a, "rb").read() == open(b, "rb").read(), hex(os.lstat(b).st_flags))
