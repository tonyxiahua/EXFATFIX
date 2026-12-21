exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs/lists_check/theirs/lib.py').read())
d = SCR + '/b01_01'
for n in ('1.2.1', '1.2.2'):
    print('==', n)
    print('SRC', [ascii(x) for x in tree(d + '/src') if 'caf' in x], 'DST', [ascii(x) for x in tree(d + '/dst_' + n) if 'caf' in x])
    for l in lines(d + '/log_%s/copy.manifest.tsv' % n):
        if 'caf' in l: print(ascii(l))
