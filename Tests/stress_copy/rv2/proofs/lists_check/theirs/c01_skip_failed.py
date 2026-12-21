# A file / a folder / something in the Trash cannot be read.  The person then says: leave it out (--skip, or "废纸篓: 不拷" in the app = --no-trash).  Does the copy come to a good end?
exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs/lists_check/theirs/lib.py').read())
d = newdir('c01', SCR)
def show(t, r, log):
    print('  %-34s rc %s  problems %s' % (t, r.rc, [p for p in probs(log) if p[0] != 'same_disk']))
def case(name, bad, opts):
    src, dst, log = ['%s/%s_%s' % (d, name, x) for x in ('src', 'dst', 'log')]
    put(src, 'good.mov', b'good'); put(src, 'sub/good2.mov', b'good2')
    p = put(src, bad, b'cannot be read')
    target = p if name != 'folder' else os.path.dirname(p)
    os.chmod(target, 0)
    print('==', name, bad, opts)
    r = new(src, dst, log); show('1st copy', r, log)
    r = new(src, dst, log, more=opts); show('2nd copy, left out on purpose', r, log)
    r = new(src, dst, log, more=opts); show('3rd, the same', r, log)
    v = check(dst, log); print('   verify alone', v.rc, v.out.strip()[-200:])
    dst2, log2 = dst + '2', log + '2'
    r = new(src, dst2, log2, more=opts); show('for comparison: a new place, left out from the start', r, log2)
    os.chmod(target, 0o755)
case('file', 'bad.mov', ['--skip', 'bad.mov'])
case('folder', 'badfolder/x.mov', ['--skip', 'badfolder'])
case('infolder', 'sub/bad.mov', ['--skip', 'sub/bad.mov'])
case('folderabove', 'sub2/bad.mov', ['--skip', 'sub2'])
case('trash', '.Trashes/501/bad.mov', ['--no-trash'])
print(d)
