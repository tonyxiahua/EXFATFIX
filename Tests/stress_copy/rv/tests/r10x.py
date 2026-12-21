import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
# R10: what is written to the disk that is being rescued before (or without) a refusal
W = place('r10y', True); rnd = random.Random(110); v = Vol(W + '/disk.img'); v.root(v.file('a.mov', rnd.randbytes(50_000))); img = v.done()
M = '/Volumes/RC10YSIM'; assert not os.path.exists(M)
subprocess.run(['hdiutil', 'create', '-quiet', '-size', '40m', '-fs', 'HFS+', '-volname', 'RC10YSIM', W + '/s.dmg'], check=True)
dev = subprocess.run(['hdiutil', 'attach', '-nobrowse', W + '/s.dmg'], capture_output=True, text=True, check=True).stdout.split()[0]
def ls(): return sorted(os.path.relpath(os.path.join(a, x), M) + ('/' if x in b else '') for a, b, c in os.walk(M) for x in b + c if '/.' not in a[len(M):] + '/' + x)
# make the program take this volume for an exFAT disk of 17.66 TB; for extract/check its device is a made-up node whose content is my image file
big = 'mounted|x=%s|fstype=exfat|blocks=%d' % (M, 17_660_000_000_000 // 4096)
def t(what, args, fake=False):
    was = ls(); r = go(args, [big + ('|node=/dev/disk999s1' if fake else ''), 'open|x=/dev/rdisk999s1|node=' + img]); new = [x for x in ls() if x not in was]
    say('%s\n   rc %d | %s\n   new on the source/large exFAT disk: %s' % (what, r.rc, ((r.err.strip() or r.out.strip()).split('\n')[-1])[:170], new or 'nothing'))
try:
    wr(M + '/Film/a.mov', b'a' * 90_000); wr(W + '/card/c.mov', b'c' * 50_000)
    t('1 extract DISK DISK/saved --log DISK/saved_log', ['extract', M, M + '/saved', '--log', M + '/saved_log'], True)
    t('2 extract DISK elsewhere --log DISK/rescue/log', ['extract', M, W + '/o2', '--log', M + '/rescue/log'], True)
    t('3 copy DISK/Film DISK/Backup --log DISK/Backup_log', ['copy', M + '/Film', M + '/Backup', '--log', M + '/Backup_log', '--speed', 'full'])
    t('4 copy CARD DISK/in/today --log elsewhere', ['copy', W + '/card', M + '/in/today', '--log', W + '/l4', '--speed', 'full'])
    t('5 copy DISK/Film elsewhere --log DISK/logs/film', ['copy', M + '/Film', W + '/o5', '--log', M + '/logs/film', '--speed', 'full'])
    t('6 check DISK --json DISK/r.json', ['check', M, '--json', M + '/r.json'], True)
    t('7 copy DISK DISK/Backup2 --log elsewhere (whole disk)', ['copy', M, M + '/Backup2', '--log', W + '/l7', '--speed', 'full'])
    t('8 copy DISK elsewhere --log DISK/l8 (whole disk)', ['copy', M, W + '/o8', '--log', M + '/l8', '--speed', 'full'])
    t('9 extract DISK DISK/saved9 --log elsewhere', ['extract', M, M + '/saved9', '--log', W + '/l9'], True)
    t('10 verify elsewhere --log DISK/v10 (a list that is not there)', ['verify', W + '/o5', '--log', M + '/v10'])
finally: say(subprocess.run(['hdiutil', 'detach', dev], capture_output=True, text=True).stdout.strip())
say(W)
