# finish_move.py SRC DST : SRC was copied to DST already, but could not be taken away (too deep somewhere): takes away here what is the same there
import os, sys, filecmp, stat
src, dst = sys.argv[1:3]; n = size = kept = 0
for d, ds, fs in os.walk(src, topdown=False):
    t = os.path.normpath(os.path.join(dst, os.path.relpath(d, src)))
    for f in fs:
        a, b = os.path.join(d, f), os.path.join(t, f)
        try:
            s, u = os.lstat(a), os.lstat(b)
            same = (stat.S_ISREG(s.st_mode) and stat.S_ISREG(u.st_mode) and s.st_size == u.st_size and filecmp.cmp(a, b, shallow=False)) or (stat.S_ISLNK(s.st_mode) and os.readlink(a) == os.readlink(b))
            if same: os.unlink(a); n += 1; size += s.st_blocks * 512
            else: kept += 1
        except OSError: kept += 1
    try: os.rmdir(d)
    except OSError: pass
print(n, 'files gone from here,', size >> 20, 'MB;', kept, 'stay')
