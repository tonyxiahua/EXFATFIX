#!/usr/bin/python3
"""
video_tools_test.py - tests the ways exFAT 硬盘医生 repairs videos (untrunc, rebuild-index) and checks them (framecheck) on
real camera files.

  cd / && /usr/bin/python3 -I video_tools_test.py BIN_DIR CASES_JSON OUT_DIR

BIN_DIR     folder with untrunc, framecheck and exfat-doctor (the app's Contents/MacOS).  With VideoTools/bin, the variable
            EXFATDOCTOR_CLI says where exfat-doctor is (.build/release/exfat-doctor)
CASES_JSON  which clips to use; kept with the footage, not in the project.  Only read:
              {"media_root": "/Volumes/SomeDisk",
               "cases": [["sony", "Folder/C0002.MP4", "Folder/C0001.MP4", "repairs"], ...]}
            each case: camera, reference clip A, clip B to damage (paths relative to media_root), and what is known of
            that camera: "repairs" (untrunc does), "rebuilds" (rebuild-index does; what untrunc makes of it is only noted),
            "fails" (neither) or "index_at_start".  The first case must be "repairs".
OUT_DIR     an empty work folder; every copy and result goes there (nothing is deleted)

For each camera a complete clip B is copied with only its first 60 % (cut at a 256 KiB boundary, so the index box
'moov' at the end is lost), untrunc rebuilds the copy with another clip A of the same camera as the model, and
framecheck decodes the result.  Cameras of the kind "rebuilds" then go through exfat-doctor: clip-info has to know them,
rebuild-index has to repair the copy with A - and without any reference if the clip has a spare index inside.  If Homebrew's
ffmpeg is installed, every repaired picture is also compared (MD5 of the decoded frame) with the original's, for "rebuilds"
the sound, too, and every picture in front of the cut has to be there.  Also: framecheck on the good originals, on a cut copy
that keeps its index at the start (Canon), and on a copy with 1 MiB zeroed in the middle (it must find errors).
Results: OUT_DIR/results.jsonl and a table on stdout.  Exit status 0 when every expectation holds.
"""
import json, os, subprocess, sys, time
import shutil

BIN, CASES_JSON, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
UNTRUNC = os.path.join(BIN, "untrunc")
FRAMECHECK = os.path.join(BIN, "framecheck")
DOCTOR = os.environ.get("EXFATDOCTOR_CLI") or os.path.join(BIN, "exfat-doctor")
FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"   # only for comparing pictures; the helpers do not need it
FFPROBE = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
CS = 262144
CUT = 0.6
with open(CASES_JSON, encoding="utf-8") as f:
    _cfg = json.load(f)
MEDIA = _cfg["media_root"]
CASES = [tuple(c) for c in _cfg["cases"]]
os.makedirs(OUT, exist_ok=True)
results = []
failures = []


def log(rec):
    results.append(rec)
    with open(os.path.join(OUT, "results.jsonl"), "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def expect(cond, what):
    if not cond:
        failures.append(what)
    return cond


def copy_prefix(src, dst, n, zero_at=None, zero_len=0):
    with open(src, "rb") as f, open(dst, "wb") as o:
        left = n
        while left > 0:
            b = f.read(min(8 << 20, left))
            if not b:
                break
            o.write(b)
            left -= len(b)
        if zero_at is not None:
            o.seek(zero_at)
            o.write(b"\0" * zero_len)


def framecheck(path, probe=False):
    t = time.time()
    r = subprocess.run([FRAMECHECK] + (["--probe"] if probe else []) + [path], capture_output=True, text=True)
    info = done = None
    for line in r.stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("event") == "info":
            info = ev
        elif ev.get("event") == "done":
            done = ev
    return {"rc": r.returncode, "info": info, "done": done, "s": round(time.time() - t, 1)}


def video_of(info):
    return next((s for s in (info or {}).get("streams", []) if s["type"] == "video" and not s.get("attached_pic")), None)


def frame_md5s(path):
    if not os.path.exists(FFMPEG):
        return None
    r = subprocess.run([FFMPEG, "-v", "error", "-threads", "0", "-i", path, "-map", "0:v:0", "-f", "framemd5", "-"],
                       capture_output=True, text=True)
    return [l.split(",")[-1].strip() for l in r.stdout.splitlines() if l and not l.startswith("#")]


def sound_of(path):
    """the first sound track, decoded"""
    if not os.path.exists(FFMPEG):
        return None
    r = subprocess.run([FFMPEG, "-v", "error", "-i", path, "-map", "0:a:0?", "-f", "s16le", "-"], capture_output=True)
    return r.stdout


def pictures_before(path, n):
    """how many pictures of a whole video lie in its first n bytes, by its own index"""
    if not os.path.exists(FFPROBE):
        return None
    r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pos,size", "-of", "json", path],
                       capture_output=True, text=True)
    return sum(1 for p in json.loads(r.stdout).get("packets", []) if "pos" in p and int(p["pos"]) + int(p["size"]) <= n)


def pictures_identical(cam, rec, key, original, repaired):
    """every repaired picture is the original's"""
    o, g = frame_md5s(original), frame_md5s(repaired)
    if o is None or g is None:
        return
    same = sum(1 for i, h in enumerate(g) if i < len(o) and o[i] == h)
    rec[key] = [same, len(g)]
    expect(len(g) > 0 and same >= 0.98 * len(g), f"{cam}: repaired pictures should be identical to the original's ({same}/{len(g)})")


def rebuilt(cam, rec, cut, ref, original):
    """the second way: rebuild-index, with a reference - or, if there is a spare index inside, without one"""
    if not os.access(DOCTOR, os.X_OK):
        expect(False, f"{cam}: no exfat-doctor in {BIN} (set EXFATDOCTOR_CLI)")
        return
    r = subprocess.run([DOCTOR, "clip-info", cut, "--json"], capture_output=True, text=True)
    try:
        look = json.loads(r.stdout)
        look = look[0] if isinstance(look, list) else look
    except ValueError:
        look = {}
    rec["clip_info"] = look
    expect(r.returncode == 0 and look.get("rebuilds"), f"{cam}: clip-info should know that rebuild-index is the way for this clip")
    ways = [("own index", None)] if look.get("spareIndex") else [("reference", ref)]
    before = pictures_before(original, os.path.getsize(cut))
    length = rec["original_check"]["decoded_until"] * os.path.getsize(cut) / os.path.getsize(original)      # about
    for name, model in ways:
        out = os.path.join(OUT, f"{cam}_rebuilt{os.path.splitext(cut)[1]}")
        t = time.time()
        p = subprocess.run([DOCTOR, "rebuild-index", cut, out, "--progress-json"] + (["--reference", model] if model else []), capture_output=True, text=True)
        said = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {}
        took = round(time.time() - t, 1)
        fixed = framecheck(out) if os.path.exists(out) else None
        got = fixed["done"]["decoded_until"] if fixed and fixed["done"] else 0
        rec["rebuild"] = {"way": name, "rc": p.returncode, "s": took, "said": said, "ok": fixed and fixed["done"]["ok"],
                          "errors": fixed and fixed["done"]["errors"], "decoded_until": got, "pictures_before_cut": before}
        expect(p.returncode == 0 and said.get("event") == "done", f"{cam}: rebuild-index should end well ({said.get('message') or p.returncode})")
        expect(fixed is not None and fixed["rc"] == 0 and fixed["done"]["ok"], f"{cam}: the rebuilt file should check without errors")
        if before is None:
            expect(got > 0.9 * length, f"{cam}: the rebuilt file should hold about as much as the cut one ({got} s of about {length:.1f} s)")
        else:
            expect(said.get("pictures") == before, f"{cam}: every picture in front of the cut should be there ({said.get('pictures')} of {before})")
        if fixed is None:
            continue
        pictures_identical(cam, rec, "rebuilt_frames_identical", original, out)
        a, b = sound_of(original), sound_of(out)
        if a and b is not None:
            n = len(b) - 16384                              # (the last pieces sound different without the ones behind them)
            rec["rebuilt_sound_identical"] = n > 0 and a[:n] == b[:n]
            expect(rec["rebuilt_sound_identical"], f"{cam}: the rebuilt sound should be identical to the original's")
        print(f"{'':7s} rebuild {took:5.1f} s -> {got} s of ~{length:.1f} s, pictures {said.get('pictures')} of {before}, by {name}, "
              f"check ok={fixed['done']['ok']} identical={rec.get('rebuilt_frames_identical')} sound={rec.get('rebuilt_sound_identical')}")


for cam, a_rel, b_rel, known in CASES:
    A, B = os.path.join(MEDIA, a_rel), os.path.join(MEDIA, b_rel)
    rec = {"camera": cam, "reference": a_rel, "damaged_from": b_rel, "known": known}
    good = framecheck(B)
    rec["original_check"] = {"rc": good["rc"], "ok": good["done"] and good["done"]["ok"], "errors": good["done"] and good["done"]["errors"],
                             "decoded_until": good["done"] and good["done"]["decoded_until"], "s": good["s"]}
    expect(good["rc"] == 0 and good["done"]["ok"], f"{cam}: the good original should check without errors")
    size = os.path.getsize(B)
    n = int(size * CUT) // CS * CS
    cut = os.path.join(OUT, f"{cam}_cut60{os.path.splitext(B)[1]}")
    if not os.path.exists(cut):
        copy_prefix(B, cut, n)
    probe = framecheck(cut, probe=True)
    rec["cut_probe"] = {"rc": probe["rc"], "opened": probe["done"]["opened"], "cut": probe["done"]["cut"],
                        "inside_until": (video_of(probe["info"]) or {}).get("inside_until")}
    if known == "index_at_start":
        expect(probe["done"]["opened"] and probe["done"]["cut"], f"{cam}: a cut file with its index at the start should open and show as cut")
        whole = framecheck(cut)
        rec["cut_check"] = {"rc": whole["rc"], "ok": whole["done"]["ok"], "cut": whole["done"]["cut"],
                            "decoded_until": whole["done"]["decoded_until"]}
        expect(whole["rc"] == 1 and whole["done"]["cut"], f"{cam}: checking the cut file should say it is cut")
        log(rec)
        print(f"{cam:7s} index at start: opens={probe['done']['opened']} cut={probe['done']['cut']} plays to {rec['cut_check']['decoded_until']} s")
        continue
    expect(not probe["done"]["opened"], f"{cam}: the cut copy (no index) should not open")
    out = os.path.join(OUT, f"{cam}_repaired{os.path.splitext(B)[1]}")
    t = time.time()
    u = subprocess.run([UNTRUNC, "-n", "-dst", out, A, cut], capture_output=True, text=True)
    rec["untrunc"] = {"rc": u.returncode, "s": round(time.time() - t, 1), "out_exists": os.path.exists(out),
                      "tail": (u.stdout + u.stderr).replace("\r", "\n").strip().splitlines()[-3:]}
    ref = framecheck(A, probe=True)
    a_dur = (ref["info"] or {}).get("duration") or 0
    est = n / (os.path.getsize(A) / a_dur) if a_dur else None
    fixed = framecheck(out) if os.path.exists(out) else None
    got = fixed["done"]["decoded_until"] if fixed and fixed["done"] else None
    rec["repaired_check"] = fixed and {"rc": fixed["rc"], "ok": fixed["done"]["ok"], "errors": fixed["done"]["errors"],
                                       "decoded_until": got, "estimated_s": est and round(est, 2), "s": fixed["s"],
                                       "frames": sum(s["frames"] for s in fixed["done"]["streams"] if s["type"] == "video")}
    share = (got or 0) / est if est else 0
    if known == "repairs":
        expect(fixed is not None and fixed["rc"] == 0 and fixed["done"]["ok"], f"{cam}: the repaired file should check without errors")
        expect(share > 0.9, f"{cam}: the repaired file should hold > 90 % of the estimated length (got {share:.0%})")
        pictures_identical(cam, rec, "frames_identical", B, out)
    elif known == "fails":
        expect(share < 0.5, f"{cam}: untrunc is known not to repair this camera; the result should look clearly short")
    print(f"{cam:7s} untrunc {rec['untrunc']['s']:5.1f} s -> {got} s of ~{est and round(est, 1)} s ({share:.0%}), "
          f"check ok={fixed and fixed['done']['ok']} identical={rec.get('frames_identical')}")
    if known == "rebuilds":
        rebuilt(cam, rec, cut, A, B)
    log(rec)

# damage inside the data must be found
B = os.path.join(MEDIA, CASES[0][2])
z = os.path.join(OUT, "sony_zeroed_1MiB.MP4")
if not os.path.exists(z):
    size = os.path.getsize(B)
    copy_prefix(B, z, size, zero_at=size // 2 // CS * CS, zero_len=1 << 20)
bad = framecheck(z)
log({"case": "zeroed_1MiB", "rc": bad["rc"], "ok": bad["done"]["ok"], "errors": bad["done"]["errors"],
     "first_error_at": [s["first_error_at"] for s in bad["done"]["streams"]], "messages": bad["done"]["messages"][:3]})
expect(bad["rc"] == 1 and bad["done"]["errors"] > 0, "a copy with 1 MiB zeroed in the middle should report errors")
print(f"zeroed  errors={bad['done']['errors']} first at {[s['first_error_at'] for s in bad['done']['streams']]}")

print("\nALL EXPECTATIONS MET" if not failures else "\nFAILED:\n  " + "\n  ".join(failures))
sys.exit(0 if not failures else 1)
