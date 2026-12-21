# N4: (a) the same play after a first copy WITH the check (the app always checks); (b) the plain case: a file is only renamed in letter case on the source;
# (c) a camera that begins to count anew after a format, lower-case names, the old clip still in the copy
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
def play(c, first):
    c.put('DCIM/IMG_1.JPG', data(1, 5000)); c.put('DCIM/IMG_2.JPG', data(2, 5000)); c.run('copy', verify=first, quiet=True)
    print('   the person sorts the copy (IMG_1.JPG goes to "best"); on the source another picture gets the name img_1.jpg')
    os.makedirs(c.dst + '/best'); os.rename(c.dst + '/DCIM/IMG_1.JPG', c.dst + '/best/IMG_1.JPG'); c.aside(c.src + '/DCIM/IMG_1.JPG'); c.put('DCIM/img_1.jpg', data(3, 6000), 1_700_100_000)
    c.run('copy'); c.run('copy'); c.run('verify', '--fresh'); print('   img_1.jpg in the copy is right: %s' % (rd(c.dst + '/DCIM/img_1.jpg') == data(3, 6000)))
c = Case('n4a_first_copy_checked'); play(c, True)
c = Case('n4b_only_renamed'); c.put('DCIM/IMG_1.JPG', data(1, 5000)); c.put('DCIM/IMG_2.JPG', data(2, 5000)); c.run('copy', quiet=True)
os.rename(c.src + '/DCIM/IMG_1.JPG', c.src + '/DCIM/img_1.jpg'); print('   IMG_1.JPG is called img_1.jpg now on the source'); c.run('copy'); c.run('copy'); c.run('verify', '--fresh'); c.tree(); list_lines(c)
c = Case('n4c_counts_anew'); c.put('DCIM/IMG_1.JPG', data(1, 5000)); c.run('copy', quiet=True); c.aside(c.src + '/DCIM/IMG_1.JPG'); c.put('DCIM/img_1.jpg', data(3, 6000), 1_700_100_000)
print('   another picture is called img_1.jpg now; the copy of the old one is in its place'); c.run('copy'); c.run('copy'); c.run('verify', '--fresh'); c.tree(); list_lines(c)
