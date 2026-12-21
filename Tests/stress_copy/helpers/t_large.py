# media-check and selftest do not write to a large exFAT disk either (played by the fault library of the second person)
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
W = place('rlarge', True); M = '/Volumes/RLARGE'; assert not os.path.exists(M)
subprocess.run(['hdiutil', 'create', '-quiet', '-size', '20m', '-fs', 'HFS+', '-volname', 'RLARGE', W + '/s.dmg'], check=True)
dev = subprocess.run(['hdiutil', 'attach', '-nobrowse', W + '/s.dmg'], capture_output=True, text=True, check=True).stdout.split()[0]
big = 'mounted|x=%s|fstype=exfat|blocks=%d' % (M, 17_660_000_000_000 // 4096)
def ls(): return sorted(os.path.relpath(os.path.join(a, x), M) for a, b, c in os.walk(M) for x in b + c if '/.' not in a[len(M):] + '/' + x)
try:
    wr(W + '/f/a.jpg', b'a' * 90)
    for args in (['media-check', W + '/f', '--json', M + '/r.json'], ['selftest', '--parts', 'media', '--work', M + '/x/st'], ['media-check', W + '/f', '--json', W + '/r.json']):
        was = ls(); r = go(args, [big]); say(args[0], args[-1][-12:], 'rc', r.rc, ((r.err.strip() or r.out.strip()).split('\n')[-1])[:170], '| new there:', [x for x in ls() if x not in was])
finally: say(subprocess.run(['hdiutil', 'detach', dev], capture_output=True, text=True).stdout.strip())
