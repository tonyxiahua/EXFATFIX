# A sequence of frames: all of one size, several in the same second (24 frames a second; the source keeps whole seconds, as HFS+ does).
# The first copy is stopped in the middle.  Then the person deletes the first frame and numbers the others anew.  The next copy says 0,
# but one frame - the first that had not been copied yet - is not in the copy: in its place lies the one that had this name before.
#   cd / && /usr/bin/python3 -I m04_frames_numbered_anew.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
c = Case('frames'); N = 12
for i in range(1, N + 1): c.put('seq/f%04d.dng' % i, data(i, 6000), 1_700_000_000 + i // 24)
c.run('copy', fx='op=open,root=src,ends=/src/seq/f0008.dng,skip=0,count=1,sig=9,err=0')     # (forced to quit; the stop button does the same)
print('   copied so far: %s' % sorted(os.listdir(c.dst + '/seq')))
print('   the person deletes the first frame and numbers the others anew')
c.aside(c.src + '/seq/f0001.dng')
for i in range(2, N + 1): os.rename(c.src + '/seq/f%04d.dng' % i, c.src + '/seq/f%04d.dng' % (i - 1))
c.run('copy'); c.run('copy'); c.run('verify', '--fresh')
rd = lambda p: open(p, 'rb').read()
for n in sorted(os.listdir(c.src + '/seq')):
    a, b = rd(c.src + '/seq/' + n), rd(c.dst + '/seq/' + n)
    if a != b: print('   WRONG: %s in the copy is not what the source has (it is the frame that was %s before)' % (n, [k for k in range(1, N + 1) if data(k, 6000) == b]))
    have = [x for x in os.listdir(c.dst + '/seq') if rd(c.dst + '/seq/' + x) == a]
    if not have: print('   MISSING: the content of %s is nowhere in the copy' % n)
# the other side of it: the copy of a frame with a bad spot is overwritten without a word by another frame that gets its name
c = Case('damaged_frame_overwritten'); N = 9
for i in range(1, N + 1): c.put('seq/f%04d.dng' % i, data(i, 6000), 1_700_000_000)
c.run('copy', fx='op=pread,root=src,ends=/src/seq/f0005.dng,from=4096,to=6000,err=5;op=open,root=src,ends=/src/seq/f0007.dng,skip=0,count=1,sig=9,err=0')
c.run('copy', fx='op=pread,root=src,ends=/src/seq/f0005.dng,from=4096,to=6000,err=5;op=open,root=src,ends=/src/seq/f0007.dng,skip=0,count=1,sig=9,err=0')
first = rd(c.dst + '/seq/f0005.dng') if os.path.exists(c.dst + '/seq/f0005.dng') else b''
print('   copied so far: %s; f0005.dng with a hole: %s' % (sorted(os.listdir(c.dst + '/seq')), first[:4096] == data(5, 6000)[:4096]))
print('   the person throws the broken frame 5 away; frame 7 (never copied yet) gets its name')
c.aside(c.src + '/seq/f0005.dng'); os.rename(c.src + '/seq/f0007.dng', c.src + '/seq/f0005.dng')
c.run('copy'); print('   what was saved of frame 5 is still somewhere in the copy: %s' % any(rd(c.dst + '/seq/' + n) == first for n in os.listdir(c.dst + '/seq')))
