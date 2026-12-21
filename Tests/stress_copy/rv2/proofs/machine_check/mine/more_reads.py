# Other places where a read error on the disk of the copy is met.
# (a) fill(): the source gives other parts at the second try; what the first try saved is taken from the old copy - and that gives one error just then
# (b) redress(): a whole copy whose first block cannot be read any more; the person gives the clip a tag on the source (Mac format) - and other clips wait
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
which = sys.argv[1:] or 'ab'
if 'a' in which:
    for hit in (None, 1, 2, 3):
        c = Case('fill'); d = data(1, 60000); c.put('DCIM/clip.mov', d)
        c.run('copy', fx='op=pread,root=src,ends=/src/DCIM/clip.mov,from=40960,to=45056,err=5', quiet=True)         # run 1: bytes 40960.. cannot be read
        e = ';op=pread,root=dst,ends=/dst/DCIM/clip.mov,from=8192,to=12288,skip=%d,count=1,err=5' % hit if hit is not None else ''
        c.run('copy', fx='op=pread,root=src,ends=/src/DCIM/clip.mov,from=8192,to=12288,err=5' + e, quiet=True)      # run 2: now it is 8192..; run 1 had these
        x = rd(c.dst + '/DCIM/clip.mov'); bad = [i for i in range(0, 60000, 4096) if x[i:i + 4096] != d[i:i + 4096]]
        print('   error at reading no. %s of that part of the old copy: the copy is whole: %s; wrong blocks at %s' % ('-' if hit is None else hit + 1, x == d, bad))
if 'b' in which:
    c = Case('redress_bad_head'); c.put('DCIM/a.mov', data(1, 5000)); c.put('DCIM/b.mov', data(2, 5000)); c.run('copy', quiet=True)
    setx(c.src + '/DCIM/a.mov', TAGS, b'bplist00\xa1\x01UGreen\x0a2'); c.put('DCIM/c.mov', data(3, 5000)); c.put('Z/d.mov', data(4, 5000)); print('   a.mov has a tag now, c.mov and d.mov are new; the first block of the copy of a.mov cannot be read any more')
    for i in range(3): c.run('copy', fx='op=pread,root=dst,ends=/dst/DCIM/a.mov,from=0,to=4096,err=5')
    c.tree(); c.run('verify', fx='op=pread,root=dst,ends=/dst/DCIM/a.mov,from=0,to=4096,err=5'); print('   ... after a check on its own:'); c.run('copy', fx='op=pread,root=dst,ends=/dst/DCIM/a.mov,from=0,to=4096,count=2,err=5'); c.tree()
