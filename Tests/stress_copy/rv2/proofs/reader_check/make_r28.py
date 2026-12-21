import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
d = (_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/')
s = open(d + 'r25_random_live.py').read()
def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a); s = s.replace(a, b)
rep("'r25/s%d'", "'r28/s%d'")
rep("A, B = int(sys.argv[1])", "LIB = BASE + '/lib/libfx2.dylib'; EX = {} if 'plain' in sys.argv else {'FX_PRETEND_SRC': 'exfat'}; ZONE = 'zone' in sys.argv\nA, B = int(sys.argv[1])")
rep("env_for(fx, out, roots) if fx or out else None)", "env_for(fx, out, roots, extra=EX))")
# the attributes of a file on exFAT are in a file beside it
rep("        try: on_source0()\n", """        try: on_source0(); beside()
""")
rep("    def on_source0():\n", """    def beside():
        for r, y, x in os.walk(src):
            for n in y + x:
                p = os.path.join(r, n)
                if n.startswith('._'):
                    if not os.path.lexists(r + '/' + n[2:]) or not xattrs(r + '/' + n[2:]): away(p)
                    continue
                if os.path.islink(p): continue
                a = xattrs(p)
                if not a: continue
                w = b'\\0\\5\\x16\\7' + repr(sorted(a.items())).encode(); q = r + '/._' + n
                if not os.path.exists(q) or get(q) != w:
                    with open(q, 'wb') as f: f.write(w)
                    t = tick(); os.utime(q, (t, t))
    def shiftzone():
        z = R.choice([-9, -8, -1, 1, 2, 5.5, 8]) * 3600
        for r, y, x in os.walk(src):
            for n in x + y:
                p = os.path.join(r, n)
                if os.path.islink(p): continue
                f = os.lstat(p); unlock(p); settimes(p, f.st_birthtime + z, f.st_mtime + z); os.chflags(p, f.st_flags)
        T[0] += z; zones.append(z); note('src: another time zone', z)
    def on_source0():
""")
rep("say = []; T = [1_700_000_000.0];", "say = []; zones = []; cbin = W + '/person'; os.makedirs(cbin); T = [1_700_000_000.0];")
rep("def files(root, partial=False): return [f for f in tree(root) if (partial or 'exfatdoctor_partial' not in f)]", "def files(root, partial=False): return [f for f in tree(root) if (partial or 'exfatdoctor_partial' not in f) and not f.split('/')[-1].startswith('._')]")
rep("elif k == 'del': mine.discard(sha(p)); away(p); touched.add(f);", "elif k == 'del': mine.discard(sha(p)); unlock(p); nbin[0] += 1; os.rename(p, cbin + '/%d' % nbin[0]); touched.add(f);")
rep("            if h in c or h not in known or h in mine: continue\n", "            if h in c or h not in known or h in mine or h in gone: continue\n")
rep("        c = contents(dst) if os.path.isdir(dst) else {}\n        for h in mine:", "        c = contents(dst) if os.path.isdir(dst) else {}; gone = contents(cbin)\n        for h in mine:")
rep("abs(st.st_birthtime - s.st_birthtime) > 2 or st.st_size < s.st_size or st.st_mtime < s.st_mtime:", "(not zones and abs(st.st_birthtime - s.st_birthtime) > 2) or st.st_size < s.st_size or (not zones and st.st_mtime < s.st_mtime):")
rep("        for _ in range(R.randint(0, 5)): on_source()\n", "        for _ in range(R.randint(0, 5)): on_source()\n        if ZONE and R.random() < 0.5: shiftzone()\n")
rep("    for f, st in now.items():\n        p, q = src + '/' + f, dst + '/' + f\n", "    for f, st in now.items():\n        p, q = src + '/' + f, dst + '/' + f\n        if os.path.basename(f).startswith('._'): continue\n")
# more things that happen to files on a source
rep("'dirmark', 'dirmark', 'rsrc', 'ds'])", "'dirmark', 'dirmark', 'rsrc', 'ds', 'again', 'dup', 'renumber'])")
rep("        elif k == 'f2d':", """        elif k == 'again':                       # the same file, put back from a backup
            subprocess.run(['/bin/cp', '-p', p, W + '/t'], check=True); away(p); os.rename(W + '/t', p); note('src put back the same', f)
        elif k == 'dup':
            n = os.path.splitext(f); n = n[0] + ' copy' + n[1]
            if not os.path.lexists(src + '/' + n): subprocess.run(['/bin/cp', '-p', p, src + '/' + n], check=True); note('src duplicate', n)
        elif k == 'renumber':                    # a sequence: 1 is deleted, 2 becomes 1, 3 becomes 2
            q = [os.path.join(os.path.dirname(f), 'S_%d.dpx' % i) for i in range(4)]; have = [x for x in q if os.path.isfile(src + '/' + x)]
            if len(have) < 4:
                t = tick()
                for x in q:
                    if not os.path.lexists(src + '/' + x): open(src + '/' + x, 'wb').write(R.randbytes(300)); settimes(src + '/' + x, t, t); know(src + '/' + x)
                note('src sequence', q[0])
            else:
                for x in q: unlock(src + '/' + x)
                away(src + '/' + q[0]); [os.rename(src + '/' + q[i + 1], src + '/' + q[i]) for i in range(3)]; note('src renumbered', q[0])
        elif k == 'f2d':""")
rep("mine.discard(old); open(p, 'wb').write(d); mine.add(sha(p));", "mine.discard(old); over.add(old); open(p, 'wb').write(d); mine.add(sha(p));")
rep("say = []; zones = [];", "say = []; zones = []; over = set();")
rep("or h in gone: continue", "or h in gone or h in over: continue")
open(d + 'r28_random_exfat.py', 'w').write(s)
