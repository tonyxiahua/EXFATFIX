import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = SCR + '/b01_01'
for n in ('1.2.1', '1.2.2'):
    print('==', n)
    print('SRC', [ascii(x) for x in tree(d + '/src') if 'caf' in x], 'DST', [ascii(x) for x in tree(d + '/dst_' + n) if 'caf' in x])
    for l in lines(d + '/log_%s/copy.manifest.tsv' % n):
        if 'caf' in l: print(ascii(l))
