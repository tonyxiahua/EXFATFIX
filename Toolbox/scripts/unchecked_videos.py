#!/usr/bin/python3
"""
unchecked_videos.py - list the videos (.mp4 / .mov) under the given folders that have no frame-check record yet
(same path, same size) in the sample-check log.  Files still being written end in ".partial" and are not listed.
Read-only; writes only OUT.  Prints how many were listed.

  unchecked_videos.py SAMPLE_CHECK.jsonl OUT.lst FOLDER...
"""
import os, sys, json, unicodedata

LOG, OUT = sys.argv[1:3]


def key(p):
    return unicodedata.normalize("NFC", os.path.realpath(p))


seen = {}
if os.path.exists(LOG):
    for line in open(LOG, encoding="utf-8", errors="surrogateescape"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("path"):
            seen[key(d["path"])] = d.get("size")
out = []
for root in sys.argv[3:]:
    for dp, dn, fn in os.walk(root):
        for n in fn:
            if n.lower().endswith((".mp4", ".mov")) and not n.startswith("._"):
                p = os.path.join(dp, n)
                try:
                    sz = os.path.getsize(p)
                except OSError:
                    continue
                if seen.get(key(p)) != sz:
                    out.append(p)
with open(OUT, "w", encoding="utf-8", errors="surrogateescape") as f:
    f.write("".join(p + "\n" for p in sorted(out)))
print(len(out))
