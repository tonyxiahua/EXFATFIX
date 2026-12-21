"""m1.py EXE IMAGEDIR : does media-check say "no problem" although it did not see everything?
Uses disk images (HFS+ and APFS) that are torn off in the middle, empty places, links, folders it may not read."""
import json, os, plistlib, subprocess, sys, time, struct, shutil
EXE, BASE = sys.argv[1], sys.argv[2]
os.makedirs(BASE, exist_ok=True)
ok = bad = 0
def expect(what, cond, detail=""):
    global ok, bad
    if cond: ok += 1; print("  ok    " + what)
    else: bad += 1; print("  WRONG %s  <%s>" % (what, detail))
def wav(n):
    data = os.urandom(n)
    return b"RIFF" + struct.pack("<I", 36 + n) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 2, 48000, 192000, 4, 16) + b"data" + struct.pack("<I", n) + data
def run(*a, **kw):
    p = subprocess.run([EXE, "media-check"] + list(a), capture_output=True, text=True, cwd="/", **kw)
    return p.returncode, p.stdout.strip().splitlines()
def attach(img, mnt):
    r = subprocess.run(["hdiutil", "attach", img, "-mountpoint", mnt, "-nobrowse", "-owners", "on", "-plist"], capture_output=True)
    if r.returncode: sys.exit(r.stderr.decode())
    return [e["dev-entry"] for e in plistlib.loads(r.stdout)["system-entities"] if e.get("mount-point")][0], min(e["dev-entry"] for e in plistlib.loads(r.stdout)["system-entities"])

# an empty folder, a folder that is a link, an unreadable folder
d = BASE + "/plain"; os.makedirs(d + "/empty"); os.makedirs(d + "/real/sub"); os.makedirs(d + "/shut/in")
open(d + "/real/a.wav", "wb").write(wav(200000)); open(d + "/real/sub/b.wav", "wb").write(wav(200000)); open(d + "/real/sub/cut.wav", "wb").write(wav(200000)[:90000])
open(d + "/shut/in/c.wav", "wb").write(wav(1000))
os.symlink(d + "/real", d + "/link")
rc, out = run(d + "/empty"); print("empty folder:", rc, out); expect("an empty folder is not called fine", rc != 0, out)
rc, out = run(d + "/link"); print("folder given as a link:", rc, out); expect("a link is followed: the broken file is found", rc == 1 and any("cut.wav" in l for l in out), out)
os.chmod(d + "/shut/in", 0)
rc, out = run(d + "/shut"); os.chmod(d + "/shut/in", 0o755); print("a folder that may not be read:", rc, out); expect("it is named", rc == 1 and any("/in" in l for l in out), out)

# a disk that is torn off while it is being checked
for fs in ("HFS+", "APFS"):
    for deep in (False, True):
        name = fs.strip("+") + ("_deep" if deep else "_quick")
        img, mnt = BASE + "/" + name + ".dmg", BASE + "/mnt_" + name
        os.makedirs(mnt)
        subprocess.run(["hdiutil", "create", "-size", "700m", "-fs", fs, "-volname", "MEDIA", "-layout", "NONE" if fs == "HFS+" else "GPTSPUD", img], check=True, capture_output=True)
        vol, whole = attach(img, mnt)
        n = 20000
        for k in range(n):
            f = "%s/Day%03d" % (mnt, k // 100); os.makedirs(f, exist_ok=True)
            open("%s/C%05d.wav" % (f, k), "wb").write(wav(4000 if k != n - 1 else 9000)[:-5000 if k == n - 1 else None])
        subprocess.run(["hdiutil", "detach", whole], capture_output=True); vol, whole = attach(img, mnt)
        for torn in (0.01, 0.5, 1, 1.5, 2):
            p = subprocess.Popen([EXE, "media-check", mnt, "--progress-json", "--json", BASE + "/%s_%s.json" % (name, torn)] + (["--deep"] if deep else []), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd="/")
            t = time.time(); seen = None
            for l in p.stdout:
                e = json.loads(l)
                if e["event"] == "progress" and e["phase"] == "check": seen = e["filesDone"]; break
            time.sleep(torn)
            r = subprocess.run(["hdiutil", "detach", whole, "-force"], capture_output=True, text=True)
            rest = p.stdout.read(); p.wait()
            j = json.load(open(BASE + "/%s_%s.json" % (name, torn)))
            st = j["stats"]
            print("%s torn off after %s files (%s): exit %d, done %d of %d, by status %s" % (name, seen, r.returncode, p.returncode, st["filesDone"], st["filesTotal"], st["byStatus"]))
            if st["filesDone"] == st["filesTotal"] and st["byStatus"].get("unreadable", 0) == 0: print("      (it was through before)")
            else:
                last = [f["detail"] for f in j["findings"] if f["format"] == "文件夹"]
                print("      findings:", len(j["findings"]), last[:3])
                expect("%s: says that it did not see everything" % name, p.returncode == 1 and st["filesDone"] < st["filesTotal"] and any("断开" in l for l in last), st)
            vol, whole = attach(img, mnt)
        subprocess.run(["hdiutil", "detach", whole], capture_output=True)
print("### %d ok, %d wrong" % (ok, bad))
