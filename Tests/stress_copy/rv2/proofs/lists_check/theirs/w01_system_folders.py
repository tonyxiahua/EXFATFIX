# a disk's own folders (.Spotlight-V100, .fseventsd, .TemporaryItems, .DocumentRevisions-V100) that cannot be opened; copied by each older tool, then 1.2.2 goes on
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('w01', BASE)
MK = {'1.2.1': lambda s, t, l: old(s, t, l), 'py1': lambda s, t, l: py(PY1, s, t, l, ['--tag', 'copy']), 'py2': lambda s, t, l: py(PY2, s, t, l, ['--tag', 'copy']), '1.2.2': lambda s, t, l: new(s, t, l)}
for nm, mk in MK.items():
    for mode in (0o700, 0):
        w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'; small_tree(s, n=4); sysd = ['.Spotlight-V100', '.fseventsd', '.TemporaryItems', '.DocumentRevisions-V100']
        for x in sysd: put(s, x + '/store.db', b'x' * 700); os.chmod(s + '/' + x, mode)
        r1 = mk(s, t, l); r2 = new(s, t, l); v = check(t, l); r3 = new(s, t, l)
        print('%-6s folders %s: run 1 rc %s | 1.2.2: %s | verify alone rc %s | again rc %s' % (nm, 'open  ' if mode else 'closed', r1.rc, brief(r2)[:170], v.rc, r3.rc), flush=True)
        ps = [(a, b[:60], c[:40]) for a, b, c in probs(l) if a != 'same_disk']
        if ps: print('        problems', ps[:5])
        print('        in the copy:', [x for x in sysd if os.path.exists(t + '/' + x)])
        w2 = newdir('w', d); rn = new(s, w2 + '/dst', w2 + '/log'); print('        the same source into a new place: rc', rn.rc)
        for x in sysd: os.chmod(s + '/' + x, 0o700)
print(d)
