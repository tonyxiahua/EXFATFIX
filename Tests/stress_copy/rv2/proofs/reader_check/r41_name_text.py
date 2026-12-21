import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
for base, fs in ((SCR, 'APFS'), (None, 'HFS+')):
    # A: "Reel" is a folder; then a file has that name on the source (an export, say), then it is a folder again
    W = newdir('r41', base); src, dst, log = W + '/src', W + '/dst', W + '/log'; put(src, 'Reel/a.mov', b'film a' * 99); put(src, 'z.txt', b'z')
    a = run(copy_args(src, dst, log)); os.rename(src + '/Reel', W + '/folder'); put(src, 'Reel', b'a file called Reel')
    b = run(copy_args(src, dst, log)); os.rename(src + '/Reel', W + '/file'); os.rename(W + '/folder', src + '/Reel'); put(src, 'Reel/b.mov', b'film b' * 99)
    for n in (3, 4): r = run(copy_args(src, dst, log)); print('%s A copy %d: %s\n     %s\n     in the copy: %s; differences: %s' % (fs, n, brief(r), P(log), tree(dst), compare(src, dst)))
    # B: clip.mov gets a new version and is called Clip.mov; later a newer version still, called clip.mov again
    W = newdir('r41', base); src, dst, log = W + '/src', W + '/dst', W + '/log'; p = put(src, 'clip.mov', b'version 1', 1_700_000_000); run(copy_args(src, dst, log))
    put(src, 'clip.mov', b'version 2 ', 1_700_005_000); os.rename(src + '/clip.mov', src + '/Clip.mov'); r = run(copy_args(src, dst, log)); print('%s B copy 2: %s %s %s' % (fs, brief(r), P(log), {f: get(dst + '/' + f).decode() for f in tree(dst)}))
    put(src, 'Clip.mov', b'version 3   ', 1_700_009_000); os.rename(src + '/Clip.mov', src + '/clip.mov')
    for n in (3, 4): r = run(copy_args(src, dst, log)); print('%s B copy %d: %s\n     %s\n     in the copy: %s' % (fs, n, brief(r), P(log), {f: get(dst + '/' + f).decode() for f in tree(dst)}))
