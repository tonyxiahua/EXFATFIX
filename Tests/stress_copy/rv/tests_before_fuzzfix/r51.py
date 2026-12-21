import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
# R51: one bad spot and where it must not matter
rnd = random.Random(151); W = place('r51', True); v = Vol(W + '/a.img', size=256 << 20, cs=32768); v.free = 1200; v.root(*[v.file('f%d.mov' % i, rnd.randbytes(100_000)) for i in range(5)]); v.done(); fat = v.fatsec * 512; end = fat + v.fatlen * 512
say('FAT at %d..%d, cluster heap at %d, bitmap at %d, up-case at %d, root at %d' % (fat, end, v.heapsec * 512, v.at(v.bmc), v.at(v.upc), v.at(v.rootc)))
def t(tag, a, b):
    i = 'pread|p=/a.img|a=%d|b=%d|err=5' % (a, b); r = go(['check', W + '/a.img'], i); n = tag.replace(' ', '_')[:40]; e = go(['extract', W + '/a.img', W + '/o_' + n, '--log', W + '/l_' + n, '--path', 'f3.mov'], i); say('%-62s check rc %d %s | extract --path f3.mov rc %d %s' % (tag, r.rc, (r.out.split('\n')[0] + r.err.strip().split('\r')[-1][-90:])[:120], e.rc, e.err.strip()[-80:]))
t('no bad spot', 1 << 40, (1 << 40) + 1); t('4 KiB behind the FAT, in free space (10 MiB)', 10 << 20, (10 << 20) + 4096); t('4 KiB in the gap between FAT and heap', end + 100, end + 101) if end + 4096 < v.heapsec * 512 else None
t('512 bytes in the FAT, at entries of no file', fat + 4 * 5000, fat + 4 * 5000 + 512); t('512 bytes in the allocation bitmap', v.at(v.bmc) + 512, v.at(v.bmc) + 1024); t('up-case table', v.at(v.upc), v.at(v.upc) + 512); t('boot sector', 0, 512); t('inside f1.mov', v.at(1204), v.at(1204) + 4096)
say(W)
