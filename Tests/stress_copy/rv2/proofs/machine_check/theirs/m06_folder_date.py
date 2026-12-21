# A file was emptied on the source (its older copy is kept, a note says so).  From then on every run gives the folder of that file in the copy
# the date of today, and a lock of the folder is gone, without a word; code 0.
#   cd / && /usr/bin/python3 -I m06_folder_date.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
c = Case('folder_date'); c.put('DCIM/a.mov', data(1, 5000)); p = c.put('DCIM/notes.txt', data(2, 500)); d = c.src + '/DCIM'; os.utime(d, (1_600_000_000,) * 2)
day = lambda p: time.strftime('%Y-%m-%d %H:%M', time.localtime(os.lstat(p).st_mtime))
c.run('copy'); print('   date of the folder: source %s, copy %s' % (day(d), day(c.dst + '/DCIM')))
print('   the file DCIM/notes.txt is emptied on the source'); open(p, 'wb').close(); os.utime(p, (1_700_000_500,) * 2); os.utime(d, (1_600_000_000,) * 2)
for k in range(2): c.run('copy', quiet=k > 0); print('   date of the folder: source %s, copy %s' % (day(d), day(c.dst + '/DCIM')))
# the same with a folder that is locked on the source
import stat
c = Case('folder_lock'); c.put('DCIM/a.mov', data(1, 5000)); p = c.put('DCIM/notes.txt', data(2, 500)); d = c.src + '/DCIM'; os.chflags(d, stat.UF_IMMUTABLE)
lock = lambda p: bool(os.lstat(p).st_flags & stat.UF_IMMUTABLE)
c.run('copy'); print('   the folder is locked: source %s, copy %s' % (lock(d), lock(c.dst + '/DCIM')))
print('   the file DCIM/notes.txt is emptied on the source'); open(p, 'wb').close(); os.utime(p, (1_700_000_500,) * 2)
for k in range(2): c.run('copy', quiet=k > 0); print('   the folder is locked: source %s, copy %s' % (lock(d), lock(c.dst + '/DCIM')))
# the more ordinary way: one file of a folder cannot be read at all (that one is named, code 1) - the folder itself gets the date of today
c = Case('folder_with_an_unreadable_file'); c.put('DCIM/a.mov', data(1, 5000)); c.put('DCIM/bad.mov', data(2, 5000)); d = c.src + '/DCIM'; os.utime(d, (1_600_000_000,) * 2)
c.run('copy', fx='op=pread,root=src,ends=/src/DCIM/bad.mov,err=5'); print('   date of the folder: source %s, copy %s' % (day(d), day(c.dst + '/DCIM')))
