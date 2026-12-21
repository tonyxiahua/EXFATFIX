# A large file with a bad spot: another try was stopped in the middle; the person puts a good version of it (from the second card) into the copy.
# Another file of the source cannot be read at first, so that there is a second pass: now the half copy is said to be of a file that is not on the source any more.
#   cd / && /usr/bin/python3 -I m11_half_copied_but_there.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
BAD = 'op=pread,root=src,ends=/src/DCIM/clip.mov,from=20000000,to=20004096,err=5'
c = Case('half_but_there'); good = data(1, 40_000_000); c.put('DCIM/clip.mov', good); c.put('DCIM/note.txt', data(2, 3000)); c.run('copy', fx=BAD)
print('   the person tries again and presses Stop in the middle'); c.run('copy', fx=BAD + ';op=pread,root=src,ends=/src/DCIM/clip.mov,from=26000000,to=26000001,count=1,sig=15,err=0')
c.tree(); print('   the person puts the good version from another card into the copy'); c.aside(c.dst + '/DCIM/clip.mov'); c.put('DCIM/clip.mov', good, side='dst')
c.put('DCIM/new.txt', data(3, 3000))
c.run('copy', fx='op=pread,root=src,ends=/src/DCIM/new.txt,count=3,err=5'); print('   clip.mov is on the source: %s; clip.mov in the copy is right: %s' % (os.path.exists(c.src + '/DCIM/clip.mov'), rd(c.dst + '/DCIM/clip.mov') == good if 'rd' in globals() else open(c.dst + '/DCIM/clip.mov', 'rb').read() == good))
c.tree(); c.run('copy'); c.tree()
