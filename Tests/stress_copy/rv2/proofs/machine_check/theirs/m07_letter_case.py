# A name differs only in its capital letters now (source), and the person has moved the copy of it away: the new file is copied to the same
# place, but the old line of the list stays.  Every check calls the good new file wrong (MISMATCH / SIZE_DIFF), for ever.
#   cd / && /usr/bin/python3 -I m07_letter_case.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
c = Case('letter_case'); c.put('DCIM/IMG_1.JPG', data(1, 5000)); c.put('DCIM/IMG_2.JPG', data(2, 5000)); c.run('copy', verify=False)
print('   the person sorts the copy (IMG_1.JPG goes to "best"), and on the source another picture gets the name img_1.jpg')
os.makedirs(c.dst + '/best'); os.rename(c.dst + '/DCIM/IMG_1.JPG', c.dst + '/best/IMG_1.JPG')
c.aside(c.src + '/DCIM/IMG_1.JPG'); c.put('DCIM/img_1.jpg', data(3, 6000), 1_700_005_000)
for k in range(2): c.run('copy')
c.run('verify', '--fresh'); print('   DCIM/img_1.jpg in the copy is right: %s' % (open(c.dst + '/DCIM/img_1.jpg', 'rb').read() == data(3, 6000))); c.manifest()
