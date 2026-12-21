import sys, subprocess
for spec in sys.argv[1:]:
    path = spec
    out = subprocess.run(["/opt/homebrew/bin/exiftool", "-q", "-q", "-m", "-n", "-T", "-MPImageStart", "-MPImageLength", "-MPF0:NumberOfImages"], capture_output=True, text=True).stdout if False else None
    r = subprocess.run(["/opt/homebrew/bin/exiftool", "-q", "-q", "-m", "-n", "-s3", "-a", "-G1", "-MPImageStart", "-MPImageLength", path], capture_output=True, text=True).stdout.split()
    d = open(path, "rb").read()
    starts = [int(x) for x in r[0::2]]; lens = [int(x) for x in r[1::2]]
    mp = [(s, l) for s, l in zip(starts, lens) if s > 0]
    first = min(s for s, l in mp) if mp else len(d)
    eoi = d.rfind(b"\xff\xd9", 0, first)
    gap = d[eoi + 2:first]
    print(path.split("/")[-1], "size", len(d), "MP images", mp, "main EOI ends", eoi + 2, "gap", len(gap), "zeros" if gap.count(0) == len(gap) else "nonzero:" + gap[:24].hex(),
          "| bytes at each MP start:", [d[s:s + 4].hex() for s, l in mp])
