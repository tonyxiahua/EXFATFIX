# No fault on the disk of the copy at all: a clip is DAMAGED (zeros in the middle); the person looks at it in a program that writes a few bytes of its own into media
# files (an ID, a star rating); then "try again".  What does the program say, and is the clip whole?
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
BAD = 'op=pread,root=src,ends=/src/DCIM/clip.mov,from=100000,to=104096,err=5'
def note_into(p, at, grow=False):                       # 24 bytes in a reserved place near the end (or added at the end), as such programs do
    with open(p, 'r+b') as f: f.seek(0 if grow else at, 2 if grow else 0); f.write(b'<xmp:Rating>5</xmp:Ratin')
def end(c, d):
    x = rd(c.dst + '/DCIM/clip.mov'); print('   zeros at 100000 in the copy: %s; the list says: %s; a whole version is somewhere in the copy: %s' % (x[100000:104096] == bytes(4096), [l[0] for l in c.rows('copy.manifest.tsv') if l[6] == 'DCIM/clip.mov'][-1], have(c.dst, d)))
for name, grow, fine in (('touched_source_still_bad', False, False), ('touched_source_fine_again', False, True), ('grown_source_fine_again', True, True)):
    c = Case(name); d = data(1, 3_000_000); c.put('DCIM/clip.mov', d); c.put('DCIM/b.mov', data(2, 5000)); c.run('copy', fx=BAD)
    print('   a program writes 24 bytes into the copy of clip.mov (%s); the source %s' % ('at its end' if grow else 'in a reserved place', 'can be read completely now' if fine else 'has its bad spot still')); note_into(c.dst + '/DCIM/clip.mov', 2_900_000, grow)
    for i in range(2): c.run('copy', fx=None if fine else BAD)
    c.run('verify', '--fresh'); end(c, d)
