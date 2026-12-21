#!/usr/bin/python3
"""
decode_check.py - play files from start to end (ffmpeg decodes every picture and sound frame) and count the errors.
Reads only.  One JSON line per file is appended to LOG; files already in LOG are skipped, so it can be run again.

  decode_check.py LOG FILE...
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, time, subprocess

FFMPEG = RP.tool("ffmpeg"); FFPROBE = RP.tool("ffprobe")
LOG = sys.argv[1]
done = set()
if os.path.exists(LOG):
    for line in open(LOG, encoding="utf-8"):
        try:
            done.add(json.loads(line)["path"])
        except (ValueError, KeyError):
            pass
with open(LOG, "a", encoding="utf-8") as log:
    for path in sys.argv[2:]:
        path = os.path.abspath(path)
        if path in done:
            continue
        t0 = time.time(); row = {"path": path, "size": os.path.getsize(path)}
        try:
            p = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                               capture_output=True, text=True)
            row["duration_s"] = round(float(p.stdout.strip() or 0), 3)
            r = subprocess.run([FFMPEG, "-v", "error", "-nostdin", "-i", path, "-map", "0:v:0?", "-map", "0:a?",
                                "-f", "null", "-"], capture_output=True, text=True)
            errs = [l for l in r.stderr.splitlines() if l.strip()]
            row.update(decode_errors=len(errs), error_sample=errs[:3], ffmpeg_exit=r.returncode)
        except Exception as e:
            row["error"] = "%s: %s" % (type(e).__name__, e)
        row["took_s"] = round(time.time() - t0, 1)
        log.write(json.dumps(row, ensure_ascii=False) + "\n"); log.flush()
        print(json.dumps(row, ensure_ascii=False), flush=True)
print("finished")
