#!/usr/bin/python3
"""
trim_at.py - make a playable file from the first CUT bytes of an MP4/MOV whose index is at the start (via
trim_index.trim with size=CUT), then decode it whole with ffmpeg.  Read-only on SRC; writes DST (via DST.partial)
and one JSON line to LOG.  Used where a longer version has decoding errors near its end: CUT is the offset of the
key frame that starts the first damaged group of pictures, so everything kept decodes cleanly.

  trim_at.py SRC DST CUT LOG
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, sys, json, subprocess, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trim_index as TI

SRC, DST, CUT, LOG = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
if os.path.lexists(DST) or os.path.lexists(DST + ".partial"):
    sys.exit("refusing: %s or its .partial exists already" % DST)
if os.path.realpath(DST + ".partial") == os.path.realpath(SRC) or os.path.realpath(DST) == os.path.realpath(SRC):
    sys.exit("refusing: DST would overwrite SRC")
if not 0 < CUT <= os.path.getsize(SRC):
    sys.exit("refusing: CUT outside the file")
t0 = time.time()
fd = os.open(SRC, os.O_RDONLY)
try:
    tmp, info = TI.trim(SRC, DST, size=CUT, pread=lambda n, off: os.pread(fd, n, off))
finally:
    os.close(fd)
row = dict(src=SRC, cut_at=CUT, **info)
r = subprocess.run([RP.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", tmp, "-f", "null", "-"],
                   capture_output=True, text=True)
errs = [l for l in r.stderr.split("\n") if l.strip()]
row.update(decode_errors=len(errs), first_errors=errs[:3])
if not errs and r.returncode == 0:
    os.rename(tmp, DST); row.update(result="playable", file=DST)
else:
    row.update(result="decode errors", file=tmp, ffmpeg_code=r.returncode)
row["took_s"] = round(time.time() - t0, 1)
with open(LOG, "a", encoding="utf-8") as f:
    f.write(json.dumps(row, ensure_ascii=False) + "\n")
print(json.dumps(row, ensure_ascii=False), flush=True)
