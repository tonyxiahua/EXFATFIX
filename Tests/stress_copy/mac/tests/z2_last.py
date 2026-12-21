# A few last questions: how SOURCE is spelled on later runs, two copies at once into one DEST, the top folder's own marks, DEST = the root of a disk,
# verify on a disk that is mounted read-only, and what verify says when attributes or an empty folder are gone
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
which = sys.argv[1:]
def want(n): return not which or n in which
def sh(*a): return subprocess.run(a, capture_output=True, text=True)
t = 1760000000; rnd = random.Random(5)
if want("spelling"):
    W = newdir("z2_spelling", AT); S = W + "/Footage Day 1"; D, LG = W + "/dst", W + "/log"; print("== SOURCE spelled differently on later runs")
    for n in ("a.mov", "sub/b.mov"): put(S + "/" + n, n.encode() * 100, t)
    print("  run 1", brief(copy(S, D, LG))); os.symlink(S, W + "/link")
    for how in (S + "/", W + "/footage DAY 1", W + "/./Footage Day 1", W + "//Footage Day 1", W + "/link", W + "/link/", W + "/link/sub/.."):
        print("  again as", how.replace(W, ""), "->", brief(copy(how, D, LG)))
    S2 = W + "/Footage Day 2"; put(S2 + "/a.mov", b"day two" * 100, t + 9); os.unlink(W + "/link"); os.symlink(S2, W + "/link"); print("  the link points to another folder now ->", brief(copy(W + "/link", D, LG)))
    os.rename(S, W + "/Footage (renamed)"); print("  the folder has been renamed ->", brief(copy(W + "/Footage (renamed)", D, LG)))
if want("two"):
    for ver in (False, True):
        for k in range(3 if not ver else 1):
            W = newdir("z2_two", AT); a, b = W + "/cardA", W + "/cardB"; D = W + "/dst"; os.makedirs(D)
            for c, s in (("A", a), ("B", b)):
                for i in range(400): put(f"{s}/CLIP/C{i:04d}.MP4", (c + str(i)).encode() * (20 + i * (3 if c == "B" else 2)), t + i)
                put(f"{s}/CLIP/Z0.MP4", (c.encode() + rnd.randbytes(999)) * 34_000, t)
            ps = [subprocess.Popen([EXE, "copy", s, D, "--log", W + "/log" + c, "--speed", "full", "--progress-json"] + (["--verify"] if ver else []), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for c, s in (("A", a), ("B", b))]
            out = [p.communicate(timeout=300) for p in ps]; print("== two copies at the same time into one DEST, two log folders", "with --verify" if ver else "without --verify")
            for p, o, c in zip(ps, out, "AB"): print("  card", c, brief(dict(rc=p.returncode, ev=events(o[0]), err=o[1]))[:420])
            print("   contents of A nowhere:", len(lost(a, D)), "| of B:", len(lost(b, D)), "| files there:", len(files(D)), "| partials left:", sum("partial" in f for f in files(D)))
            for c, s in (("A", a), ("B", b)):
                bad = 0
                for m in manifest(W + "/log" + c):
                    if m[0] == "OK" and (not os.path.isfile(D + "/" + m[7]) or sha(D + "/" + m[7]) != m[5]): bad += 1
                print("   card", c, "- lines OK in the list whose file has other content now:", bad, "| verify --fresh now:", brief(verify(D, W + "/log" + c, "--fresh"))[:200])
if want("root"):
    W = newdir("z2_root", AT); S, D, LG = W + "/My Film", W + "/dst/My Film", W + "/log"; put(S + "/a.mov", b"a" * 100, t); put(S + "/Day 1/b.mov", b"b" * 100, t)
    for p in (S, S + "/Day 1"): xset(p, "com.apple.metadata:_kMDItemUserTags", b"bplist00\xa1\x01URed\x0a6\x08\x0a" + b"\0" * 20); xset(p, "com.apple.metadata:kMDItemFinderComment", b"bplist00[the comment" + b"\0" * 20); settimes(p, t - 900000, t - 800000); os.chflags(p, 0x8000)
    print("== marks, dates and attributes of SOURCE itself"); print("  run 1", brief(copy(S, D, LG))); print("     notes:", problems(LG), errs(LG))
    for n, p, q in (("My Film (the top)", S, D), ("Day 1", S + "/Day 1", D + "/Day 1")):
        x, y = os.lstat(p), os.lstat(q); print("    ", n, "| attributes", xlist(p), "->", xlist(q), "| date kept:", int(x.st_mtime) == int(y.st_mtime), "| hidden", bool(x.st_flags & 0x8000), "->", bool(y.st_flags & 0x8000))
if want("volroot"):
    W = newdir("z2_volroot", AT); S, LG = W + "/src", W + "/log"; D = APFS + "/mnt/hfsx"; print("== DEST is the top of a disk"); have = set(os.listdir(D)); u = str(int(time.time()))
    for n in ("z2 a.mov", "z2 folder/b.mov", ".DS_Store", ".fseventsd/x", ".Trashes/501/thrown.mov", "Icon\r"): put(S + "/" + n, (n + u).encode() * 50, t)
    for k in (1, 2, 3): print("  run", k, brief(copy(S, D, LG)), problems(LG))
    print("     new at the top:", sorted(set(os.listdir(D)) - have), "| lost:", lost(S, D)); print("  verify --fresh", brief(verify(D, LG, "--fresh")))
if want("readonly"):
    for fs, kind in (("HFS+", "hfs"), ("APFS", "apfs")):
        W = newdir("z2_ro_" + kind, AT); img = f"{W}/ro.dmg" if False else f"{APFS}/img/z2_{kind}_{int(time.time())}.dmg"; sh("hdiutil", "create", "-megabytes", "60", "-type", "UDIF", "-fs", fs, "-volname", "z2" + kind, "-nospotlight", img); mp = f"{APFS}/mnt/z2_{kind}"; os.makedirs(mp, exist_ok=True)
        def attach(*x):
            r = sh("hdiutil", "attach", "-nobrowse", "-noautofsck", *x, "-mountpoint", mp, img); return [l.split()[0] for l in r.stdout.splitlines() if l.startswith("/dev/")][0]
        def detach(dev):
            for i in range(8):
                x = sh("hdiutil", "detach", dev)
                if x.returncode == 0: return True
                time.sleep(1)
            return False
        S, D, LG = W + "/src", mp + "/dst", W + "/log"; data = {k: rnd.randbytes(700_000) for k in ("a", "b", "c")}; dev = attach()
        try:
            for k in data: put(f"{S}/{k}.mov", data[k], t)
            print("==", fs, "copy --verify", brief(copy(S, D, LG))); sh("sync"); print("   detached:", detach(dev)); dev = None
            blob = open(img, "rb").read(); at = {k: blob.index(data[k][200704:200768]) for k in data}; del blob; dev = attach("-readonly")
            st = sh("mount").stdout; print("   mounted read-only:", any(mp in l and "read-only" in l for l in st.splitlines())); good = all(open(f"{D}/{k}.mov", "rb").read() == data[k] for k in data)
            for k in ("a", "c"):
                with open(img, "r+b") as f: f.seek(at[k] + 5); x = f.read(1); f.seek(at[k] + 5); f.write(bytes([x[0] ^ 255])); f.flush(); os.fsync(f.fileno())
            print("   a and c changed below the file system; a normal read (memory) still right:", good and all(open(f"{D}/{k}.mov", "rb").read() == data[k] for k in data))
            r = verify(D, LG, "--fresh"); print("   verify --fresh:", brief(r), {v[3][:1]: v[0] for v in vrows(LG)})
        finally: print("   detached:", detach(dev) if dev else True); os.rename(img, W + "/ro.dmg") if False else None
if want("attrs"):
    W = newdir("z2_attrs"); S, D, LG = W + "/src", W + "/dst", W + "/log"; put(S + "/old font", b"", t); xset(S + "/old font", "com.apple.ResourceFork", b"the whole font " * 4000); put(S + "/tagged.mov", b"film" * 50, t); xset(S + "/tagged.mov", "com.apple.metadata:_kMDItemUserTags", b"bplist00tags" + b"\0" * 20); os.makedirs(S + "/empty folder"); put(S + "/z.mov", b"z", t)
    print("== what verify says when attributes or an empty folder are gone from the copy"); print("  copy", brief(copy(S, D, LG))); print("     attributes in the copy:", {n: xlist(D + "/" + n) for n in ("old font", "tagged.mov")})
    for n, a in (("old font", b"com.apple.ResourceFork"), ("tagged.mov", b"com.apple.metadata:_kMDItemUserTags")): L.removexattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]; print("     removed from", n, L.removexattr(os.fsencode(D + "/" + n), a, 1))
    os.rmdir(D + "/empty folder"); os.utime(D + "/old font", (t, t)); print("  verify --fresh", brief(verify(D, LG, "--fresh"))); r = copy(S, D, LG); print("  copy again", brief(r), problems(LG)); print("     attributes in the copy:", {n: xlist(D + "/" + n) for n in ("old font", "tagged.mov")}, "| empty folder:", os.path.isdir(D + "/empty folder"))
