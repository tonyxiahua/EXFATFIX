# sizes.py DIR... : what folders really take on the disk (with a limit of time), and files with holes in them
import os, sys, time
t0 = time.time()
for top in sys.argv[1:]:
    n = b = h = 0; done = True
    st = [top]
    while st:
        if time.time() - t0 > 50: done = False; break
        d = st.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try: s = e.stat(follow_symlinks=False)
                    except OSError: continue
                    if e.is_dir(follow_symlinks=False): st.append(e.path)
                    else:
                        n += 1; b += s.st_blocks * 512
                        if s.st_size > 1 << 33 and s.st_blocks * 512 < s.st_size // 2: h += 1
        except OSError: pass
    print('%8.0f MB %7d files, %d with holes%s  %s' % (b / 1e6, n, h, '' if done else ' (not finished)', os.path.basename(top)))
