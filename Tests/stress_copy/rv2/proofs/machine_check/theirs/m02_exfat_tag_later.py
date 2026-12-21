# The source is an exFAT disk (here: a folder that calls itself one).  A file has no tag when it is copied; then the person gives it a tag in
# Finder: macOS puts it into a new file "._clip.mov" beside it.  The next copies say 0, and the tag never gets into the copy.
#   cd / && /usr/bin/python3 -I m02_exfat_tag_later.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
TAG = b'bplist00\xa1\x01UGreen\x0a2'

def double(c, rel):          # what Finder leaves on an exFAT disk: the attribute, and the file that holds it
    d, n = os.path.split(rel); p = c.src + '/' + rel; setx(p, TAGS, TAG)
    c.put(d + '/._' + n, b'\x00\x05\x16\x07\x00\x02\x00\x00Mac OS X        ' + bytes(60) + TAG)

for what, before in (('tag_on_a_file_without_any', False), ('tag_on_a_file_that_had_one', True)):
    c = Case(what); c.put('DCIM/clip.mov', data(1, 5000)); c.put('DCIM/b.mov', data(2, 5000))
    if before:
        setx(c.src + '/DCIM/clip.mov', 'user.other', b'x'); c.put('DCIM/._clip.mov', b'\x00\x05\x16\x07\x00\x02\x00\x00Mac OS X        ' + bytes(40) + b'x', 1_600_000_000)
    c.run('copy', fake='exfat'); print('   the person gives DCIM/clip.mov a green tag'); double(c, 'DCIM/clip.mov')
    for k in range(2): c.run('copy', fake='exfat'); print('   the tag is in the copy: %s' % (getx(c.dst + '/DCIM/clip.mov', TAGS) == TAG))
    c.manifest()
# the same on any other disk, when the first copy was made by version 1.2.1 (its lists do not say how a file was then)
c = Case('tag_after_a_copy_of_1.2.1'); c.put('DCIM/clip.mov', data(1, 5000)); new = EXE; EXE = R + '/exfat-doctor-121'
c.run('copy', verify=False); EXE = new; print('   the person gives DCIM/clip.mov a green tag'); setx(c.src + '/DCIM/clip.mov', TAGS, TAG)
for k in range(2): c.run('copy'); print('   the tag is in the copy: %s' % (getx(c.dst + '/DCIM/clip.mov', TAGS) == TAG))
c.manifest()
