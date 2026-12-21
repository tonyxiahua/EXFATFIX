import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
import struct, zlib
# a file as macOS stores it compressed: no data of its own, the content (zlib) sits in the attribute com.apple.decmpfs, mark UF_COMPRESSED
W = newdir('n51c', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'; want = {}
for i in range(6):
    text = (b'line %d of the text\n' % i) * (100 + i * 150); p = put(src, 'App/t%d.txt' % i, b'', None); want['App/t%d.txt' % i] = hashlib.sha256(text).hexdigest()
    setx(p, 'com.apple.decmpfs', struct.pack('<IIQ', 0x636d7066, 3, len(text)) + zlib.compress(text)); setx(p, 'com.apple.metadata:_kMDItemUserTags', b'red'); os.chflags(p, 0x20); os.utime(p, (1_700_000_000, 1_700_000_000))
print('on the source: compressed', sum(1 for f in want if os.lstat(src + '/' + f).st_flags & 0x20), 'of', len(want), '| content as written:', all(sha(src + '/' + f) == want[f] for f in want))
r = run(copy_args(src, dst, log)); print(brief(r), [p for p in problems(log) if p[0] != 'same_disk'], '| as the source:', compare(src, dst), '| content right:', all(sha(dst + '/' + f) == want[f] for f in want)); r = run(copy_args(src, dst, log)); print('again:', brief(r))
