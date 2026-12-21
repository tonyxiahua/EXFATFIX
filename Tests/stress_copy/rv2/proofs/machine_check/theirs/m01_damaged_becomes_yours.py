# A file with an unreadable spot is copied with a hole (DAMAGED, code 1).  At the next run the copier reads that copy back.  If that
# reading fails once - the disk of the copy is pulled out or goes away for a moment, or gives one error - the copy is called "yours"
# (changed by the person), the damage is forgotten, and from then on copy and verify say 0.
#   cd / && /usr/bin/python3 -I m01_damaged_becomes_yours.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
BAD = 'op=pread,root=src,ends=/src/DCIM/clip.mov,from=100000,to=104096,err=5'      # a bad sector on the source, for ever


def story(name, **fault):
    c = Case(name); c.put('DCIM/clip.mov', data(1, 3_000_000)); c.put('DCIM/b.mov', data(2, 5000)); os.makedirs(c.dst)
    c.run('copy', fx=BAD)
    print('   now the person tries again, and the disk of the copy has one moment of trouble:')
    c.run('copy', **{k: (BAD + ';' + v if k == 'fx' else v) for k, v in fault.items()})
    print('   and once more, the disk of the copy is fine (the source still has its bad spot):')
    c.run('copy', fx=BAD); c.run('verify'); c.run('verify', '--fresh')
    a, b = open(c.src + '/DCIM/clip.mov', 'rb').read(), open(c.dst + '/DCIM/clip.mov', 'rb').read()
    print('   the copy is the same as the source: %s; zeros in it at 100000: %s' % (a == b, not any(b[100352:104096 // 4096 * 4096]))); c.manifest()


story('one_error', fx='op=pread,root=dst,ends=/dst/DCIM/clip.mov,skip=0,count=1,err=5')
# the disk of the copy is pulled out (or its cable slips) while the damaged copy is read back; the lists are on another disk
story('pulled_out', out='root=dst,nth=%s,stale=0,gone=4,cached=0,statok=0' % os.environ.get('NTH', '19'))
