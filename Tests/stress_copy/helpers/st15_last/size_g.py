# how large is the folder the user may delete: bytes on the disk and number of items, per first level
import os, sys, time
g = sys.argv[1]; t0 = time.time(); tot = [0, 0]
for e in sorted(os.scandir(g), key=lambda e: e.name):
    n = b = 0
    if e.is_dir(follow_symlinks=False):
        for r, ds, fs in os.walk(e.path):
            n += len(ds) + len(fs)
            for f in fs:
                try: b += os.lstat(os.path.join(r, f)).st_blocks * 512
                except OSError: pass
    else: n = 1; b = e.stat(follow_symlinks=False).st_blocks * 512
    tot[0] += n; tot[1] += b
    print('%10d items %9.1f GB  %s' % (n, b / 1e9, e.name), flush=True)
print('%10d items %9.1f GB  TOTAL  %.0f s' % (tot[0], tot[1] / 1e9, time.time() - t0), flush=True)
