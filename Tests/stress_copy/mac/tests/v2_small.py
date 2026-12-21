# Small questions: other people's Trash, attributes added later, changes within one second, --skip on a case-sensitive disk, a signed package
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import sys; sys.path.insert(0, (_EXFAT_STRESS_HOME + "/mac"))
from lib import *
which = sys.argv[1:]; t = 1760000000; rnd = random.Random(3)
def want(n): return not which or n in which
CS, AX = APFS + "/mnt/apfscs/t", APFS + "/mnt/hfsx/t"
if want("trash"):
    for title, mode, people in (("cannot be listed; 501 is mine, 502 somebody else's", 0o333, ("501", "502")), ("can be listed; only 502, which may not be opened", 0o755, ("502",)), ("can be listed; 501, and 502 which may not be opened", 0o755, ("501", "502")), ("cannot be listed; only 502", 0o333, ("502",))):
        W = newdir("v2_trash", AT); S, D, LG = W + "/src", newdir("v2_trash_dst") + "/dst", W + "/log"; put(S + "/film.mov", b"film", t)
        for p in people: put(f"{S}/.Trashes/{p}/thrown away by {p}.mov", p.encode() * 100, t)
        if "502" in people: os.chmod(S + "/.Trashes/502", 0)
        os.chmod(S + "/.Trashes", mode); r = copy(S, D, LG); print(f"== Trash: {title}\n  ", brief(r)); print("   in the copy:", sorted(files(D)), "| problems:", problems(LG), "| trashUnread:", last(r, "copied").get("trashUnread"))
        os.chmod(S + "/.Trashes", 0o755); [os.chmod(S + "/.Trashes/502", 0o755) for p in people if p == "502"]
if want("later"):
    print("== attributes and marks given on the source after the first copy"); W = newdir("v2_later", AT); S, D, LG = W + "/src", newdir("v2_later_dst") + "/dst", W + "/log"
    for n in ("tagged.mov", "locked.mov", "hidden.mov", "script", "plain.mov", "Folder/in.mov", "old font", "red.mov"): put(f"{S}/{n}", n.encode(), t)
    xset(S + "/red.mov", "com.apple.metadata:_kMDItemUserTags", b"red"); print("   run 1", brief(copy(S, D, LG)))
    xset(S + "/tagged.mov", "com.apple.metadata:_kMDItemUserTags", b"red"); xset(S + "/Folder", "com.apple.metadata:kMDItemFinderComment", b"the good takes"); xset(S + "/red.mov", "com.apple.metadata:_kMDItemUserTags", b"green, the final one"); m = os.lstat(S + "/old font").st_mtime; xset(S + "/old font", "com.apple.ResourceFork", rnd.randbytes(5000)); print("   writing a resource fork changes the date:", os.lstat(S + "/old font").st_mtime != m); os.utime(S + "/old font", (t, t)); os.chmod(S + "/script", 0o755); os.chflags(S + "/locked.mov", 2); os.chflags(S + "/hidden.mov", 0x8000)
    for i in (2, 3): print(f"   run {i}", brief(copy(S, D, LG)))
    a, b = tree(S), tree(D); print("   not carried over:", [(k, {f: (a[k][f], b[k][f]) for f in ("c", "fl", "x", "mode") if a[k][f] != b[k][f]}) for k in a if any(a[k][f] != b[k][f] for f in ("c", "fl", "x", "mode"))], "| notes:", problems(LG))
    for k in S, D:
        for p in files(k).values(): os.chflags(p, 0)
if want("second"):
    print("== saved twice within one second, the same size (APFS keeps nanoseconds, the list whole seconds)"); W = newdir("v2_second", AT); S, D, LG = W + "/src", newdir("v2_second_dst") + "/dst", W + "/log"
    put(S + "/project.json", b'{"cut": "A", "frames": 1200}', t); settimes(S + "/project.json", t - 1000, t + 0.10); print("   run 1", brief(copy(S, D, LG)))
    with open(S + "/project.json", "r+b") as f: f.write(b'{"cut": "B", "frames": 1300}')
    settimes(S + "/project.json", t - 1000, t + 0.85); r = copy(S, D, LG); print("   run 2, after it was saved again 0.75 s later", brief(r)); print("   the source:", open(S + "/project.json").read(), "| the copy:", open(D + "/project.json").read(), "| dates", os.lstat(S + "/project.json").st_mtime, os.lstat(D + "/project.json").st_mtime); r = verify(D, LG, "--fresh"); print("   verify --fresh", brief(r), "| notes:", problems(LG))
if want("skip"):
    print("== --skip on a case-sensitive source"); W = newdir("v2_skip", CS); S, D, LG = W + "/src", W + "/dst", W + "/log"; put(S + "/A/clip.mov", b"small letters", t); put(S + "/A/CLIP.mov", b"capitals", t); put(S + "/A/café.mov", b"nfc", t)
    r = copy(S, D, LG, "--skip", "A/clip.mov"); print("  ", brief(r), "| left out:", last(r, "copied").get("skippedOther"), "| in the copy:", sorted(files(D)), "| lost:", lost(S, D))
if want("package"):
    print("== a signed package with links and programs"); W = newdir("v2_package", AT); S, D, LG = W + "/src", newdir("v2_package_dst") + "/dst", W + "/log"; A = S + "/My Player.app/Contents"
    os.makedirs(A + "/MacOS"); os.makedirs(A + "/Frameworks/Kit.framework/Versions/A/Resources"); os.makedirs(A + "/Resources/zh-Hans.lproj"); shutil.copyfile("/bin/ls", A + "/MacOS/Player"); os.chmod(A + "/MacOS/Player", 0o755)
    put(A + "/Info.plist", b'<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict><key>CFBundleExecutable</key><string>Player</string><key>CFBundleIdentifier</key><string>test.player</string><key>CFBundlePackageType</key><string>APPL</string></dict></plist>'); put(A + "/Resources/zh-Hans.lproj/InfoPlist.strings", b'"CFBundleName" = "x";'); put(A + "/Resources/run.sh", b"#!/bin/sh\necho\n", None, 0o755); xset(A + "/Resources/run.sh", "user.note", b"n")
    F = A + "/Frameworks/Kit.framework"; shutil.copyfile("/bin/cat", F + "/Versions/A/Kit"); os.chmod(F + "/Versions/A/Kit", 0o755); put(F + "/Versions/A/Resources/Info.plist", b'<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict><key>CFBundleExecutable</key><string>Kit</string><key>CFBundleIdentifier</key><string>test.kit</string><key>CFBundlePackageType</key><string>FMWK</string></dict></plist>')
    os.symlink("A", F + "/Versions/Current"); os.symlink("Versions/Current/Kit", F + "/Kit"); os.symlink("Versions/Current/Resources", F + "/Resources")
    def sign(*a): p = subprocess.run(["/usr/bin/codesign", *a], capture_output=True, text=True); return p.returncode, (p.stderr or p.stdout).strip().replace("\n", " ")[-200:]
    print("   signing:", sign("-s", "-", "-f", F), sign("-s", "-", "-f", S + "/My Player.app")); print("   the source:", sign("--verify", "--deep", "--strict", S + "/My Player.app"))
    for i in (1, 2): print(f"   run {i}", brief(copy(S, D, LG)))
    print("   the copy:", sign("--verify", "--deep", "--strict", D + "/My Player.app")); a, b = tree(S), tree(D); print("   differences:", [(k, a[k], b.get(k)) for k in a if k not in b or any(a[k][f] != b[k][f] for f in ("c", "m", "b", "fl", "x", "mode"))], "| only there:", [k for k in b if k not in a]); p = subprocess.run([D + "/My Player.app/Contents/MacOS/Player", D], capture_output=True, text=True); print("   the program in the copy runs:", p.returncode, p.stdout.strip())
