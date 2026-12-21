#!/usr/bin/python3
"""
real_sw.py WORKDIR IMAGEDIR FS -- COMMAND...     FS: HFS+ or APFS.  No exFAT here: a real exFAT disk is mounted.
(real_outage.py for the app's own copier: its unfinished files are called .exfatdoctor_partial; DELAY=ms slows its reading down)

Makes a disk image in IMAGEDIR, fills it, mounts it, starts COMMAND (words {src} {dst} {log} are filled in), and pulls the
disk out by force while it copies: in the middle of a large file, again later, and while it lists folders; puts another
disk of the same name in its place for a while.  Then compares every file with what was written to the image.
Only images that this script made are detached (checked by the path of the image file).
"""
import os as _os_env; _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md")
import os, sys, hashlib, random, subprocess, plistlib, time, json, threading
WORK, IMGS, FS = sys.argv[1:4]; CMD = sys.argv[sys.argv.index("--") + 1:]
if os.path.exists(WORK): sys.exit("WORKDIR must be new")
os.makedirs(WORK); os.makedirs(IMGS, exist_ok=True)
MB = 1 << 20; NAME = "CFTEST"; BLOB = random.Random(5).getrandbits(8 * 4 * MB).to_bytes(4 * MB, "big")


def sh(*a): return subprocess.run(a, capture_output=True, text=True)
def make(tag, size):
    p = f"{IMGS}/{tag}.dmg"; r = sh("/usr/bin/hdiutil", "create", "-size", size, "-fs", FS, "-volname", NAME, "-layout", "GPTSPUD", p); assert r.returncode == 0, r.stderr; return p
def attached(img):
    """[(device, mount point)] of this image"""
    out = []
    for im in plistlib.loads(subprocess.run(["/usr/bin/hdiutil", "info", "-plist"], capture_output=True).stdout).get("images", []):
        if os.path.realpath(im.get("image-path", "")) == os.path.realpath(img): out += [(e.get("dev-entry"), e.get("mount-point")) for e in im["system-entities"]]
    return out
def attach(img):
    r = subprocess.run(["/usr/bin/hdiutil", "attach", "-nobrowse", "-noverify", "-plist", img], capture_output=True); assert r.returncode == 0, r.stderr
    return next(e["mount-point"] for e in plistlib.loads(r.stdout)["system-entities"] if e.get("mount-point"))
def detach(img):
    devs = sorted((d for d, _ in attached(img) if d), key=len)
    if not devs: return
    r = sh("/usr/bin/hdiutil", "detach", devs[0], "-force"); say(f"   pulled out {devs[0]} ({os.path.basename(img)}): {r.returncode} {r.stderr.strip()}")
t0 = time.time(); notes = []
def say(m): line = f"[{time.time() - t0:6.1f}] {m}"; print(line, flush=True); notes.append(line)
def data(seed, n):
    out = bytearray()
    while len(out) < n: out += hashlib.sha256(f"{seed}/{len(out)}".encode()).digest() + BLOB[32:]
    return bytes(out[:n])


img = make("right", "900m"); other = make("wrong", "900m"); want = {}
def fill(image, wrong):
    m = attach(image)
    def put(rel, b):
        p = f"{m}/{rel}"; os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f: f.write(b)
        os.utime(p, (1_600_000_000, 1_600_000_000))
        if not wrong: want[rel] = hashlib.sha256(b).hexdigest()
    put("A/big1.mov", data("W" if wrong else "b1", 350 * MB + 999)); put("M/big2.mov", data("W2" if wrong else "b2", 200 * MB + 1))
    for i in range(400): put(f"B/d{i % 20:02d}/f{i:03d}.jpg", data(("W" if wrong else "s") + str(i), 60_000 + i))
    for i in range(300): put(f"Z/e{i:03d}/only.txt", f"{'WRONG' if wrong else 'right'} {i}".encode())
    detach(image)
fill(other, True); fill(img, False); src = attach(img); say(f"{FS}: {src}, {len(want)} files"); assert src == f"/Volumes/{NAME}", src
dst, logd = WORK + "/dst", WORK + "/log"; os.makedirs(logd); cmd = [c.format(src=src, dst=dst, log=logd) for c in CMD]; out = open(WORK + "/output.txt", "wb"); env = dict(os.environ)
if os.environ.get("DELAY"): env.update(DYLD_INSERT_LIBRARIES=(_EXFAT_STRESS_OLD + "/audit2/cases/fault/libfx.dylib"), FX_ROOTS="src=" + src, FX="op=pread,root=src,err=0,delay=" + os.environ["DELAY"] + ";op=open,root=src,err=0,delay=4")
pr = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, env=env)


def size_of(rel):
    for p in (f"{dst}/{rel}.exfatdoctor_partial", f"{dst}/{rel}"):
        try: return os.stat(p).st_size
        except OSError: pass
    return 0
def wait(what, cond, limit=150):
    t = time.time()
    while time.time() - t < limit and pr.poll() is None:
        if cond(): say(f"-- {what}"); return True
        time.sleep(0.002)
    say(f"!! never: {what} (copier: {pr.poll()})"); return False
def tail(n=1): return b"".join(open(WORK + "/output.txt", "rb").readlines()[-n:]).decode(errors="replace").strip()
def pull(seconds, swap=False):
    detach(img)
    if swap:
        m = attach(other); say(f"   ANOTHER disk of the same name is at {m}"); time.sleep(5); detach(other)
    time.sleep(seconds); m = attach(img); say(f"   back at {m}")


moments = []
if wait("1: in the middle of big1", lambda: 120 * MB < size_of("A/big1.mov") < 340 * MB): moments.append(1); pull(4)
if wait("2: while the small files are copied", lambda: os.path.isdir(f"{dst}/B/d07")): moments.append(2); pull(3)
if wait("3: in the middle of big2, with another disk in its place", lambda: 60 * MB < size_of("M/big2.mov") < 190 * MB): moments.append(3); pull(2, swap=True)
if wait("4: while folders are listed", lambda: os.path.isdir(f"{dst}/Z/e080")): moments.append(4); pull(3)
t = time.time()
while pr.poll() is None and time.time() - t < 240: time.sleep(0.1)
if pr.poll() is None: say("!! still running, stopping it"); pr.terminate(); pr.wait()
out.close(); say(f"copier ended with {pr.returncode}; pulled out at moments {moments}")
bad = []; have = {os.path.relpath(os.path.join(r, f), dst) for r, _, fs in os.walk(dst) for f in fs}
for rel, h in want.items():
    p = f"{dst}/{rel}"
    if not os.path.exists(p): bad.append(f"missing {rel}"); continue
    g = hashlib.sha256(open(p, "rb").read()).hexdigest()
    if g != h: bad.append(f"differs {rel}")
extra = sorted(have - set(want)); rows = {}
with open(logd + "/t.manifest.tsv", encoding="utf-8") as f:
    next(f)
    for l in f: c = l.rstrip("\n").split("\t"); rows[c[6]] = c
lies = [r for r, h in want.items() if rows.get(r, ["-"] * 6)[0] == "OK" and rows[r][5] != h]; no_row = [r for r in want if r not in rows]
say(f"files right {len(want) - len(bad)} of {len(want)}; wrong or missing {len(bad)} {bad[:5]}; left over {extra[:5]}; OK with a wrong checksum {len(lies)} {lies[:3]}; without a row {len(no_row)}")
detach(img); detach(other); left = attached(img) + attached(other); say(f"still attached: {left}")
good = pr.returncode == 0 and not bad and not extra and not lies and not no_row and moments == [1, 2, 3, 4]; say("RESULT " + ("PASS" if good else "FAIL")); json.dump(dict(good=good, bad=bad, lies=lies, moments=moments, code=pr.returncode, notes=notes), open(WORK + "/result.json", "w"), indent=1, ensure_ascii=False)
sys.exit(0 if good else 1)
