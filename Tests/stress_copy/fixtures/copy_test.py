#!/usr/bin/env python3
"""End-to-end test of `exfat-doctor copy` and `verify` on an ordinary folder tree.

  copy_test.py EXFAT_DOCTOR_BINARY WORKDIR

Builds WORKDIR/src (names in several scripts, AppleDouble files, extended attributes, a symlink, empty
folders, a file to skip, a big file), then checks: a copy that is stopped and goes on, copy + verify, what a check
report says to leave out, a corrupted copy that verify must catch and the next copy repairs, and commands that must be
refused.  (Disks that drop out and bad spots: `exfat-doctor selftest`.)  Only writes inside WORKDIR.
"""
import hashlib, json, os, plistlib, random, signal, subprocess, sys, time

exe, work = sys.argv[1], os.path.abspath(sys.argv[2])
src, dst, log = os.path.join(work, 'src'), os.path.join(work, 'dst'), os.path.join(work, 'log')
for d in (src, dst, log):
    if os.path.exists(d) and os.listdir(d):
        sys.exit('%s is not empty; give a fresh WORKDIR' % d)
rnd = random.Random(7)
fails = []


def check(what, ok):
    print(('  ok   ' if ok else '  FAIL ') + what)
    if not ok:
        fails.append(what)


def put(rel, data, mtime=None):
    p = os.path.join(src, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(data)
    if mtime:
        os.utime(p, (mtime, mtime))


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


# ---- the source tree ----
put('a.txt', b'hello\n', 1600000000)
put('空文件.txt', b'', 1600000100)
put('Projects/剪辑 v2/timeline.drp', rnd.randbytes(123457), 1700000000)
put('Projects/剪辑 v2/._timeline.drp', b'\x00\x05\x16\x07' + rnd.randbytes(400))      # AppleDouble companion
put('Projects/Ünïcödé café/photo.JPG', rnd.randbytes(2_000_003), 1710000000)
put('Projects/name with spaces & symbols #1 (final).mov', rnd.randbytes(70_001), 1720000000)
put('big/footage.mxf', rnd.randbytes(48 * 1024 * 1024 + 17), 1730000000)                # > 32 MiB: no-cache path
put('MacMade/mac_lost.jpg', rnd.randbytes(5000))                                          # on the skip list
put('MacMade/mac_ok.jpg', rnd.randbytes(6000))
os.makedirs(os.path.join(src, 'empty folder/inner'), exist_ok=True)
os.symlink('../a.txt', os.path.join(src, 'Projects/link to a'))
subprocess.run(['/usr/bin/xattr', '-w', 'com.example.note', '测试 note', os.path.join(src, 'a.txt')], check=True)
subprocess.run(['/usr/bin/xattr', '-w', 'com.example.dir', 'folder attr', os.path.join(src, 'Projects')], check=True)
# a report of the check of the disk that src is on: only the fields that copy reads, with paths from the top of the disk
mount = subprocess.run(['/bin/df', '-P', src], capture_output=True, text=True).stdout.splitlines()[-1].split('%')[-1].strip()
uuid = plistlib.loads(subprocess.run(['/usr/sbin/diskutil', 'info', '-plist', mount], capture_output=True).stdout)['VolumeUUID']
size = os.statvfs(src).f_frsize * os.statvfs(src).f_blocks
real = os.path.realpath(src)
top = (real[len(mount.rstrip('/')) + 1:] if real.startswith(mount.rstrip('/') + '/') else real.lstrip('/')) + '/'


def write_report(name, uuid):
    p = os.path.join(work, name)
    with open(p, 'w') as f:
        json.dump({'volumeUUID': uuid, 'volumeLabel': 'TEST', 'volumeBytes': size, 'skipForCopy': [top + 'MacMade/mac_lost.jpg'],
                   'partlyOverwritten': [], 'doubtful': [top + 'MacMade/mac_ok.jpg']}, f)
    return p


report = write_report('report.json', uuid)

# ---- 1. stop a paused copy; a half-copied file that nobody has a record of must not be trusted ----
print('1. stop while paused')
ctl = os.path.join(work, 'control.txt')
with open(ctl, 'w') as f:
    f.write('pause\n')
p = subprocess.Popen([exe, 'copy', src, dst, '--log', log, '--control', ctl, '--progress-json',
                      '--report', report], stdout=subprocess.PIPE, text=True)
time.sleep(3)
p.send_signal(signal.SIGTERM)
p.communicate(timeout=60)
check('stopped copy exits with code 3 (got %d)' % p.returncode, p.returncode == 3)
os.makedirs(os.path.join(dst, 'big'), exist_ok=True)
with open(os.path.join(src, 'big/footage.mxf'), 'rb') as f:
    head = f.read(30 << 20)
with open(os.path.join(dst, 'big/footage.mxf.exfatdoctor_partial'), 'wb') as f:
    f.write(head[:20 << 20] + bytes(10 << 20))
with open(ctl, 'w') as f:
    f.write('full\n')

print('2. resume + verify')
out = subprocess.run([exe, 'copy', src, dst, '--log', log, '--control', ctl, '--verify', '--progress-json',
                      '--report', report], capture_output=True, text=True)
events = [json.loads(l) for l in out.stdout.splitlines() if l.startswith('{')]
done = [e for e in events if e.get('event') == 'done']
check('resumed copy + verify exit 0 (got %s; stderr %s)' % (out.returncode, out.stderr.strip()[-300:]), out.returncode == 0)
ver = [e for e in events if e.get('event') == 'verified']
check('verify reports no problems: %s' % (ver[-1] if ver else None), bool(ver) and ver[-1].get('problems', 1) == 0)

for rel in ['a.txt', '空文件.txt', 'Projects/剪辑 v2/timeline.drp', 'Projects/剪辑 v2/._timeline.drp',
            'Projects/Ünïcödé café/photo.JPG', 'Projects/name with spaces & symbols #1 (final).mov',
            'big/footage.mxf', 'MacMade/mac_ok.jpg']:
    a, b = os.path.join(src, rel), os.path.join(dst, rel)
    check('same content: ' + rel, os.path.isfile(b) and sha(a) == sha(b))
    if os.path.isfile(b):
        check('same modification time: ' + rel, int(os.stat(a).st_mtime) == int(os.stat(b).st_mtime))
        check('same creation time: ' + rel, int(os.stat(a).st_birthtime) == int(os.stat(b).st_birthtime))
check('skipped file was not copied', not os.path.exists(os.path.join(dst, 'MacMade/mac_lost.jpg')))
check('empty folders copied', os.path.isdir(os.path.join(dst, 'empty folder/inner')))
lk = os.path.join(dst, 'Projects/link to a')
check('symlink copied as a symlink', os.path.islink(lk) and os.readlink(lk) == '../a.txt')
x = subprocess.run(['/usr/bin/xattr', '-p', 'com.example.note', os.path.join(dst, 'a.txt')], capture_output=True, text=True)
check('file extended attribute copied', x.stdout.strip() == '测试 note')
x = subprocess.run(['/usr/bin/xattr', '-p', 'com.example.dir', os.path.join(dst, 'Projects')], capture_output=True, text=True)
check('folder extended attribute copied', x.stdout.strip() == 'folder attr')
left = [os.path.join(r, f) for r, _, fs in os.walk(dst) for f in fs if 'exfatdoctor_partial' in f]
check('no partial files left', not left)

print('3. corrupted copy must be caught')
victim = os.path.join(dst, 'Projects/Ünïcödé café/photo.JPG')
with open(victim, 'r+b') as f:
    f.seek(1_000_000)
    b = f.read(1)
    f.seek(1_000_000)
    f.write(bytes([b[0] ^ 0xFF]))
os.utime(victim, (1710000000, 1710000000))           # (the disk did it: with a new date it would count as edited by the person)
os.remove(os.path.join(dst, 'a.txt'))
mine = os.path.join(dst, 'Projects/name with spaces & symbols #1 (final).mov')
with open(mine, 'ab') as f:
    f.write(b'edited in the copy')
out = subprocess.run([exe, 'verify', dst, '--log', log, '--tag', 'copy', '--fresh', '--progress-json'], capture_output=True, text=True)
events = [json.loads(l) for l in out.stdout.splitlines() if l.startswith('{')]
ver = [e for e in events if e.get('event') == 'verified']
v = ver[-1] if ver else {}
check('verify exits 1 on problems (got %d)' % out.returncode, out.returncode == 1)
check('one mismatch found (%s)' % v.get('mismatch'), v.get('mismatch') == 1)
check('one missing file found (%s)' % v.get('missing'), v.get('missing') == 1)
check('the one that the person has edited is not called wrong (%s)' % v.get('changed'), v.get('changed') == 1 and v.get('problems') == 2)

print('4. the next copy repairs it')
out = subprocess.run([exe, 'copy', src, dst, '--log', log, '--speed', 'full', '--verify', '--progress-json', '--report', report],
                     capture_output=True, text=True)
cop = [json.loads(l) for l in out.stdout.splitlines() if l.startswith('{') and '"copied"' in l]
check('copy + verify exit 0 (got %d)' % out.returncode, out.returncode == 0)
check('two files were copied again (%s)' % (cop[-1].get('filesCopied') if cop else None), bool(cop) and cop[-1].get('filesCopied') == 2)
check('both are right again', all(sha(os.path.join(src, r)) == sha(os.path.join(dst, r)) for r in ['a.txt', 'Projects/Ünïcödé café/photo.JPG']))
with open(mine, 'rb') as f:
    check('what the person has edited stayed as it was', f.read().endswith(b'edited in the copy'))

print('5. what must be refused')
other = write_report('report_of_another_disk.json', '00000000-0000-0000-0000-000000000001')
old = os.path.join(work, 'report_of_an_old_version.json')
with open(old, 'w') as f:
    json.dump({'volumeLabel': 'TEST', 'volumeBytes': size, 'skipForCopy': []}, f)
new = os.path.join(work, 'not made')
for what, args in [('a misspelled option', ['copy', src, new, '--log', log, '--verfy']),
                   ('the report of another disk', ['copy', src, new, '--log', os.path.join(work, 'log2'), '--report', other]),
                   ('a report that does not say which disk', ['copy', src, new, '--log', os.path.join(work, 'log2'), '--report', old]),
                   ('a destination inside the source', ['copy', src, os.path.join(src, 'x'), '--log', os.path.join(work, 'log2')]),
                   ('a log folder inside the source', ['copy', src, new, '--log', os.path.join(src, 'log')]),
                   ('the log of another source', ['copy', os.path.join(src, 'Projects'), new, '--log', log]),
                   ('a disk that is not there', ['copy', '/Volumes/no such disk/x', new, '--log', os.path.join(work, 'log2')]),
                   ('a destination on a disk that is not there', ['copy', src, '/Volumes/no such disk/x', '--log', os.path.join(work, 'log2')])]:
    out = subprocess.run([exe] + args, capture_output=True, text=True)
    check('%s is refused (%s)' % (what, out.stderr.strip()[-120:]), out.returncode == 2 and not os.path.exists(new))
check('nothing was written into the source', sorted(os.listdir(src)) == sorted(['a.txt', '空文件.txt', 'Projects', 'big', 'MacMade', 'empty folder']))

print('\n%d failed' % len(fails))
sys.exit(1 if fails else 0)
