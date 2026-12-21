import subprocess, sys, collections
def pk(path, t=None):
    cmd = ["/opt/homebrew/bin/ffmpeg", "-v", "error", "-nostdin", "-i", path]
    if t: cmd += ["-t", t]
    cmd += ["-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-f", "framemd5", "-"]
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    d = collections.defaultdict(list)
    for l in out.splitlines():
        if l.startswith("#") or not l.strip(): continue
        f = [x.strip() for x in l.split(",")]
        d[f[0]].append((f[4], f[5]))   # size, md5
    return d
a, b = sys.argv[1], sys.argv[2]
B = pk(b); A = pk(a, sys.argv[3])
for s in sorted(B):
    n = len(B[s]); m = sum(1 for x, y in zip(A[s], B[s]) if x == y)
    first_bad = next((i for i, (x, y) in enumerate(zip(A[s], B[s])) if x != y), None)
    print("stream", s, "placed packets", n, "piece packets", len(A[s]), "identical in order", m, "first difference", first_bad)
