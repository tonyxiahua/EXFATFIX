#!/usr/bin/python3
"""
test_untrunc.py - does untrunc (github.com/anthwlock/untrunc) repair videos from the user's own cameras correctly?

For each camera a complete clip B from the main copy is damaged ON A COPY in two ways that occur on the Expansion drive:
  cut       only the first 60 % of the file, cut on a 256 KiB cluster boundary (the index box 'moov' at the end is lost)
  headless  only the middle part (40 %..80 %) without any file start, behind a made-up header (ftyp of the reference + mdat)
untrunc then rebuilds each damaged copy with another clip A from the same folder as reference.  Every frame of the
result is decoded and compared (MD5 of the decoded picture) with the frames of the undamaged original B.
Reads the main copy on Rescue only; writes only into OUT_DIR.

  test_untrunc.py UNTRUNC MIRROR_ROOT OUT_DIR CASES.json

CASES.json: [["camera", "reference clip A", "clip B to damage"], ...], paths relative to MIRROR_ROOT;
see examples/test_untrunc_cases.example.json.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, struct, subprocess, json, time

UNTRUNC, MIRROR, OUT, CASES_FILE = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
FFMPEG = RP.tool("ffmpeg"); FFPROBE = RP.tool("ffprobe")
CS = 262144
CASES = [tuple(c) for c in json.load(open(CASES_FILE, encoding="utf-8"))]
os.makedirs(OUT, exist_ok=True)


def boxes(path):
    out = []; pos = 0; size = os.path.getsize(path)
    with open(path, "rb") as f:
        while pos + 8 <= size:
            f.seek(pos); h = f.read(16)
            n, t = struct.unpack(">I4s", h[:8])
            if n == 1:
                n = struct.unpack(">Q", h[8:16])[0]
            elif n == 0:
                n = size - pos
            if n < 8:
                break
            out.append((t.decode("latin-1"), pos, n)); pos += n
    return out


def copy_range(src, dst, start, end, header=b""):
    with open(src, "rb") as f, open(dst, "wb") as o:
        o.write(header); f.seek(start); left = end - start
        while left > 0:
            b = f.read(min(8 << 20, left))
            if not b:
                break
            o.write(b); left -= len(b)


def frame_hashes(path):
    r = subprocess.run([FFMPEG, "-v", "error", "-threads", "0", "-i", path, "-map", "0:v:0", "-f", "framemd5", "-"],
                       capture_output=True, text=True)
    return [l.split(",")[-1].strip() for l in r.stdout.splitlines() if l and not l.startswith("#")], r.stderr.strip()[-300:]


def probe(path):
    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_name,codec_tag_string,width,height,r_frame_rate,nb_frames:format=duration",
                        "-of", "json", path], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"error": r.stderr[-300:]}


def longest_run(orig, got):
    """number of frames of 'got' that appear, in order and without gaps, in the original"""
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
for label, ref_rel, test_rel in CASES:
    ref = os.path.join(MIRROR, ref_rel); test = os.path.join(MIRROR, test_rel)
    ext = os.path.splitext(test)[1]
    size = os.path.getsize(test); bx = boxes(test)
    row = {"camera": label, "reference": ref_rel, "test": test_rel, "size": size,
           "layout": " ".join(f"{t}@{p}+{n}" for t, p, n in bx), "probe": probe(test)}
    t0 = time.time(); orig, err = frame_hashes(test); row["orig_frames"] = len(orig); row["orig_decode_s"] = round(time.time() - t0, 1)
    ftyp = b""
    for t, p, n in boxes(ref):
        if t == "ftyp":
            with open(ref, "rb") as f:
                f.seek(p); ftyp = f.read(n)
    cut_end = (size * 6 // 10) // CS * CS
    h_start = (size * 4 // 10) // CS * CS; h_end = (size * 8 // 10) // CS * CS
    variants = {
        "cut": (0, cut_end, b""),
        "headless": (h_start, h_end, ftyp + struct.pack(">I4sQ", 1, b"mdat", 16 + h_end - h_start)),
    }
    for vname, (s, e, hdr) in variants.items():
        broken = os.path.join(OUT, f"{label}_{vname}{ext}")
        fixed = os.path.join(OUT, f"{label}_{vname}_fixed{ext}")
        copy_range(test, broken, s, e, hdr)
        if os.path.exists(fixed):
            os.rename(fixed, fixed + ".old")
        args = [UNTRUNC, "-n", "-dst", fixed] + (["-s"] if vname == "headless" else []) + [ref, broken]
        t0 = time.time()
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=1200)
            rc, log = r.returncode, (r.stdout + r.stderr)
        except subprocess.TimeoutExpired:
            rc, log = "timeout", ""
        v = {"bytes_given": e - s, "untrunc_rc": rc, "untrunc_s": round(time.time() - t0, 1),
             "untrunc_log_tail": log.strip().splitlines()[-4:] if log else []}
        if os.path.exists(fixed):
            got, ferr = frame_hashes(fixed)
            run, at = longest_run(orig, got)
            v.update(fixed_bytes=os.path.getsize(fixed), fixed_probe=probe(fixed), fixed_frames=len(got),
                     frames_identical_to_original=run, match_starts_at=at, decode_errors=ferr[-200:])
        else:
            v["fixed_bytes"] = 0
        row[vname] = v
        print(json.dumps({"camera": label, "variant": vname, **{k: v[k] for k in v if k in ("untrunc_rc", "fixed_frames", "frames_identical_to_original", "match_starts_at", "untrunc_s")}},
                         ensure_ascii=False), flush=True)
    report.append(row)
with open(os.path.join(OUT, "report.json"), "w") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
