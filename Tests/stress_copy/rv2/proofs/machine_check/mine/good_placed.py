# The person puts a good version (from a second card) in the place of a DAMAGED copy; and: a version repaired by a tool (other content).  What do the runs say?
exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs/machine_check/mine/k.py').read())
BAD = 'op=pread,root=src,ends=/src/DCIM/clip.mov,from=100000,to=104096,err=5'
for name, new in (('good_placed', data(1, 3_000_000)), ('repaired_by_a_tool', data(9, 2_800_000)), ('repaired_longer', data(9, 3_100_000))):
    c = Case(name); d = data(1, 3_000_000); c.put('DCIM/clip.mov', d); c.put('DCIM/b.mov', data(2, 5000)); c.run('copy', fx=BAD, quiet=True)
    print('   the person puts another version into the copy (%d bytes%s)' % (len(new), ', the whole clip' if new == d else '')); c.aside(c.dst + '/DCIM/clip.mov'); c.put('DCIM/clip.mov', new, 1_750_000_000, 'dst')
    for i in range(2): c.run('copy', fx=BAD)
    print('   what the person has put there is still there: %s' % (rd(c.dst + '/DCIM/clip.mov') == new)); c.tree()
