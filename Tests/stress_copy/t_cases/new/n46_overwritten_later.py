import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
import plistlib
# The disk was copied first, then checked: the check says that the content of two files was overwritten by others (what the Mac shows of them is wrong).  Then the copy again, with the report of the check.
P = lambda: [p for p in problems(log) if p[0] != 'same_disk']
info = plistlib.loads(subprocess.run(['/usr/sbin/diskutil', 'info', '-plist', '/System/Volumes/Data'], stdout=subprocess.PIPE).stdout)
W = newdir('n46', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'; top = os.path.realpath(src).lstrip('/'); rep = W + '/report.json'
for n in 'abc': put(src, 'Reel/%s.mov' % n, n.encode() * 3000)
json.dump(dict(volumeLabel='x', volumeBytes=1, volumeUUID=info['VolumeUUID'], createdAt='2026-12-01 10:10:10', skipForCopy=[top + '/Reel/a.mov'], partlyOverwritten=[top + '/Reel/b.mov'], doubtful=[]), open(rep, 'w'))
print('copy without a report  :', brief(run(copy_args(src, dst, log))), P())
r = run(copy_args(src, dst, log, more=['--report', rep])); print('copy with the report   :', brief(r), P(), {k: v for k, v in r.last('copied').items() if 'kipped' in k and v}); print('   errors.tsv:', [e[1:] for e in errors(log) if e[1] != 'same_disk']); print('   in the copy:', sorted(tree(dst))); print('   manifest (last lines):', [(m[0], m[6]) for m in manifest(log)][-4:])
r = run(['verify', dst, '--log', log, '--fresh']); print('verify --fresh         : rc=%d %s' % (r.rc, r.out.strip()))
W2 = newdir('n46', SCR + '/new'); r = run(copy_args(src, W2 + '/dst', W2 + '/log', more=['--report', rep])); log = W2 + '/log'; print('for comparison, a copy with the report from the beginning:', brief(r), P(), sorted(tree(W2 + '/dst')))
