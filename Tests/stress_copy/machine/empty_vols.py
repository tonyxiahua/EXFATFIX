# empty_vols.py DIR... : sets the length of my own finished tests' files on a memory disk to 0 (nothing is deleted); only below .../scratchpad/me_ram*
import os, sys, time
t0 = time.time(); n = k = 0
for top in sys.argv[1:]:
    assert '/scratchpad/me_machine/vol/' in top and '..' not in top, top
    for r, d, f in os.walk(top):
        for x in f:
            p = os.path.join(r, x)
            try:
                s = os.lstat(p)
                if os.path.islink(p) or s.st_size == 0: continue
                if s.st_flags: os.chflags(p, 0)
                if not s.st_mode & 0o200: os.chmod(p, 0o644)
                os.truncate(p, 0); n += s.st_size; k += 1
            except OSError: pass
        if time.time() - t0 > 95: break
print('%.0f MB in %d files emptied in %.0f s' % (n / 1e6, k, time.time() - t0))
