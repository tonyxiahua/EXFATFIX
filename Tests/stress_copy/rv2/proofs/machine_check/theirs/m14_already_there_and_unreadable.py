# The same file lies in the copy already (put there by the person from another card, with another date); the source has a bad spot in it.
#   cd / && /usr/bin/python3 -I m14_already_there_and_unreadable.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
BAD = 'op=pread,root=src,ends=/src/DCIM/clip.mov,from=100000,to=104096,err=5'; good = data(1, 300_000)
other = good[:98304] + data(9, 8192) + good[98304 + 8192:]
for name, d in (('same', good), ('other_bytes_where_the_source_cannot_be_read', other)):
    c = Case('there_' + name[:5]); p = c.put('DCIM/clip.mov', good, 1_600_000_000); setx(p, TAGS, b'bplist-green'); c.put('DCIM/clip.mov', d, 1_500_000_000, side='dst')
    for k in range(2):
        c.run('copy', fx=BAD); q = c.dst + '/DCIM/clip.mov'
        print('   date of the copy %d (source 1600000000), tag in the copy %s, content like the original %s' % (os.stat(q).st_mtime, getx(q, TAGS) is not None, open(q, 'rb').read() == good))
    c.run('verify', '--fresh'); c.manifest(); c.tree()
