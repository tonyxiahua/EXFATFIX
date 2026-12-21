#!/usr/bin/python3
"""
test_rebuild.py - does rebuild_index.py repair DJI and iPhone (ProRes) clips from the user's own cameras correctly?

For each case a complete clip B from the main copy is damaged ON A COPY in the two ways found on the Expansion drive:
  cut    only the first 60 % of the file (cut on a 256 KiB cluster boundary; the index at the end is lost)
  piece  only the bytes 40 %..80 % (raw clusters from the middle, no file start at all)
rebuild_index.py then rebuilds each with another clip A as reference.  Checks:
  picture  every frame is decoded and compared (MD5 of the decoded picture) with the frames of the original B
  sound    the decoded sound is compared sample by sample with the original's, and for pieces the offset between
           picture and sound is measured against the original (0 ms = in sync)
Reads the main copy on Rescue only; writes only into OUT_DIR.

  test_rebuild.py MIRROR_ROOT OUT_DIR CASES.json [case ...]

CASES.json: {"name": ["reference clip A", "clip B to damage"], ...}, paths relative to MIRROR_ROOT;
see examples/test_rebuild_cases.example.json.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, subprocess, time
TOOLS = os.path.dirname(os.path.abspath(__file__))
REBUILD = os.path.join(TOOLS, "rebuild_index.py")
FFMPEG = RP.tool("ffmpeg"); FFPROBE = RP.tool("ffprobe")
CS = 262144
MIRROR, OUT, CASES_FILE = sys.argv[1], sys.argv[2], sys.argv[3]
CASES = {k: tuple(v) for k, v in json.load(open(CASES_FILE, encoding="utf-8")).items()}
only = sys.argv[4:] or list(CASES)
os.makedirs(OUT, exist_ok=True)


def copy_range(src, dst, a, b):
    with open(src, "rb") as f, open(dst, "wb") as o:
        f.seek(a); left = b - a
        while left > 0:
            d = f.read(min(8 << 20, left))
            if not d:
                break
            o.write(d); left -= len(d)


def frame_hashes(path):
    r = subprocess.run([FFMPEG, "-v", "error", "-nostdin", "-i", path, "-map", "0:v:0", "-f", "framemd5", "-"],
                       capture_output=True, text=True)
    return [l.split(",")[-1].strip() for l in r.stdout.splitlines() if l and not l.startswith("#")], r.stderr.strip()[-300:]


def pcm(path):
    r = subprocess.run([FFMPEG, "-v", "error", "-nostdin", "-i", path, "-map", "0:a:0", "-f", "s16le", "-ac", "2", "-ar", "48000", "-"],
                       capture_output=True)
    return r.stdout


def start_times(path):
    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_type,start_time,r_frame_rate", "-of", "json", path],
                       capture_output=True, text=True)
    out = {}
    for s in json.loads(r.stdout).get("streams", []):
        if s["codec_type"] in ("video", "audio") and s["codec_type"] not in out:
            fr = s.get("r_frame_rate", "0/1").split("/")
            out[s["codec_type"]] = (float(s.get("start_time") or 0), float(fr[0]) / float(fr[1]) if float(fr[1]) else 0)
    return out


def longest_run(orig, got):
    pos = {}
    for i, h in enumerate(orig):
        pos.setdefault(h, []).append(i)
    best = 0; best_at = None
    for start in range(len(got)):
        for i0 in pos.get(got[start], [])[:3]:
            k = 0
            while start + k < len(got) and i0 + k < len(orig) and got[start + k] == orig[i0 + k]:
                k += 1
            if k > best:
                best, best_at = k, (start, i0)
        if best >= len(got) - start:
            break
    return best, best_at


report = []
for label in only:
    ref_rel, test_rel = CASES[label]
    ref = os.path.join(MIRROR, ref_rel); test = os.path.join(MIRROR, test_rel)
    ext = os.path.splitext(test)[1]; size = os.path.getsize(test)
    orig, _ = frame_hashes(test); orig_pcm = pcm(test); orig_st = start_times(test)
    row = {"case": label, "reference": ref_rel, "test": test_rel, "orig_frames": len(orig), "orig_sound_s": round(len(orig_pcm) / 192000, 3)}
    variants = {"cut": (0, (size * 6 // 10) // CS * CS), "piece": ((size * 4 // 10) // CS * CS, (size * 8 // 10) // CS * CS)}
    for vname, (a, b) in variants.items():
        broken = os.path.join(OUT, f"{label}_{vname}{ext}"); fixed = os.path.join(OUT, f"{label}_{vname}_fixed{ext}")
        copy_range(test, broken, a, b)
        if os.path.exists(fixed):
            os.rename(fixed, fixed + ".old")
        t0 = time.time()
        r = subprocess.run(["/usr/bin/python3", REBUILD, "--check"] + (["--piece"] if vname == "piece" else []) + [ref, broken, fixed],
                           capture_output=True, text=True)
        try:
            info = json.loads(r.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            info = {"ok": False, "error": (r.stdout + r.stderr)[-600:]}
        v = {"bytes_given": b - a, "rebuild": info, "rebuild_s": round(time.time() - t0, 1)}
        if info.get("ok"):
            got, ferr = frame_hashes(fixed)
            run, at = longest_run(orig, got)
            v.update(fixed_frames=len(got), frames_identical=run, match=at, decode_errors=ferr[-200:])
            fp = pcm(fixed); st = start_times(fixed)
            if vname == "cut":
                n = min(len(fp), len(orig_pcm)); k = 0
                while k < n and fp[k] == orig_pcm[k]:
                    k += 1
                if k < n:                        # find first differing byte quickly
                    lo = 0
                    for blk in range(0, n, 65536):
                        if fp[blk:blk + 65536] != orig_pcm[blk:blk + 65536]:
                            lo = blk; break
                    k = lo
                    while k < n and fp[k] == orig_pcm[k]:
                        k += 1
                v.update(sound_s=round(len(fp) / 192000, 3), sound_identical_s=round(k / 192000, 3))
            elif fp and at:
                s = 9600 * 4                        # 0.2 s into the piece's sound (skip the decoder's start-up frame)
                needle = fp[s:s + 19200 * 4]
                p = orig_pcm.find(needle)
                if p >= 0 and p % 4 == 0:
                    same = 0
                    while s + same < len(fp) and p + same < len(orig_pcm) and fp[s + same] == orig_pcm[p + same]:
                        same += 1
                    k0 = at[1] - at[0]               # original frame number of the piece's first frame
                    fps = orig_st["video"][1]
                    t_sound_out = st["audio"][0] + s / 192000 - st["video"][0]
                    t_sound_orig = orig_st["audio"][0] + p / 192000 - (orig_st["video"][0] + k0 / fps)
                    v.update(sound_s=round(len(fp) / 192000, 3), sound_found_at_s=round(p / 192000, 3),
                             sound_identical_s=round(same / 192000, 3),
                             av_offset_ms=round((t_sound_out - t_sound_orig) * 1000, 1))
                else:
                    v.update(sound_s=round(len(fp) / 192000, 3), sound_found_at_s=None)
        row[vname] = v
        print(json.dumps({"case": label, "variant": vname, **{k: v[k] for k in v if k != "rebuild"},
                          "rebuild_ok": info.get("ok"), "err": info.get("error"),
                          "frames": info.get("frames"), "decode_err": info.get("decode_errors")}, ensure_ascii=False), flush=True)
    report.append(row)
with open(os.path.join(OUT, "report.json"), "w") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
print("finished")
