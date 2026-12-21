#!/usr/bin/python3
"""
sample_check_batch.py - run sample_check.py on many video files, one JSON line per file in LOG (files already in LOG
are skipped, so it can be run again).  Reads only.

  sample_check_batch.py LOG LISTFILE        (LISTFILE: one absolute path per line)

Each line: {"path", "size", "verdict": "OK" | "BAD" | "NO_INDEX" | "ERROR", "bad_samples", "checked_tracks", "report"}
OK = every sample of every checked track (H.264/HEVC/ProRes video, AAC audio, DJI djmd) is what the index says.
"""
import os, sys, json, subprocess, time

LOG, LST = sys.argv[1:3]
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_check.py")
done = set()
if os.path.exists(LOG):
    for line in open(LOG, encoding="utf-8", errors="surrogateescape"):
        try:
            done.add(json.loads(line)["path"])
        except (ValueError, KeyError):
            pass
paths = [l.rstrip("\n") for l in open(LST, encoding="utf-8", errors="surrogateescape") if l.strip()]
CHECKED = ("hvc1", "hev1", "avc1", "avc3", "apch", "apcn", "apcs", "apco", "ap4h", "ap4x", "mp4a", "djmd")
with open(LOG, "a", encoding="utf-8", errors="surrogateescape") as log:
    for i, p in enumerate(paths, 1):
        if p in done or not os.path.isfile(p):
            continue
        t0 = time.time(); row = {"path": p, "size": os.path.getsize(p)}
        r = subprocess.run(["/usr/bin/python3", TOOL, p, "--ranges", "10"], capture_output=True, text=True,
                           errors="surrogateescape")
        try:
            rep = json.loads(r.stdout)
            tr = [t for t in rep["tracks"] if t["fourcc"] in CHECKED]
            bad = sum(t["bad"] for t in tr)
            row.update(verdict="OK" if bad == 0 else "BAD", bad_samples=bad,
                       checked_tracks=[t["fourcc"] for t in tr], report=rep)
        except (ValueError, KeyError):
            row.update(verdict="NO_INDEX" if "no moov" in (r.stderr + r.stdout) else "ERROR",
                       error=(r.stderr or r.stdout)[-300:])
        row["took_s"] = round(time.time() - t0, 1)
        log.write(json.dumps(row, ensure_ascii=False) + "\n"); log.flush()
        print("%d/%d %s %s" % (i, len(paths), row["verdict"], p), flush=True)
print("finished")
