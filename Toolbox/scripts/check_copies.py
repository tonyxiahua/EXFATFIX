#!/usr/bin/python3
"""
check_copies.py - play every complete copy found by find_copies.py from start to end (ffmpeg decodes picture and
sound, every decoding error is counted).  Photos (CR3) only get a structure check.  Nothing is written to the mirror.

  check_copies.py MIRROR_ROOT COPIES_TSV LOG

One JSON line per copy in LOG; copies already in LOG are skipped (the command can be run again).
Copies standing in for damaged DJI/iPhone videos are checked first.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, time, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp4lib

MIRROR, COPIES, LOG = sys.argv[1:4]
FFMPEG = RP.tool("ffmpeg"); FFPROBE = RP.tool("ffprobe")
AV = (".mp4", ".mov", ".mxf", ".wav", ".mp3", ".m4a", ".aac", ".mts")

todo = []
with open(COPIES) as f:
    next(f)
    for line in f:
        x = line.rstrip("\n").split("\t")
        if x[7] == "yes" and x[3] not in todo:
            todo.append(x[3])
todo.sort(key=lambda p: (not os.path.basename(p).startswith(("DJI_", "IMG_")), p))
done = set()
if os.path.exists(LOG):
    for line in open(LOG):
        try:
            done.add(json.loads(line)["copy"])
        except ValueError:
            pass

with open(LOG, "a") as log:
    for rel in todo:
        if rel in done:
            continue
        path = os.path.join(MIRROR, rel); t0 = time.time(); row = {"copy": rel}
        ext = os.path.splitext(rel)[1].lower()
        try:
            if ext in AV:
                p = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                   capture_output=True, text=True)
                row["duration_s"] = round(float(p.stdout.strip() or 0), 3)
                r = subprocess.run([FFMPEG, "-v", "error", "-nostdin", "-i", path, "-map", "0:v:0?", "-map", "0:a?",
                                    "-f", "null", "-"], capture_output=True, text=True)
                errs = [l for l in r.stderr.splitlines() if l.strip()]
                row.update(kind="av", decode_errors=len(errs), error_sample=errs[:3], ffmpeg_exit=r.returncode)
            else:
                boxes = [t for t, *_ in mp4lib.top_level(path)]
                row.update(kind="photo", structure_ok=b"moov" in boxes, boxes=[b.decode("latin-1") for b in boxes[:8]])
        except Exception as e:
            row["error"] = "%s: %s" % (type(e).__name__, e)
        row["took_s"] = round(time.time() - t0, 1)
        log.write(json.dumps(row, ensure_ascii=False) + "\n"); log.flush()
        print(json.dumps(row, ensure_ascii=False), flush=True)
print("finished")
