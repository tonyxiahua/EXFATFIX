import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
import plistlib
# the check of the disk knows files that macOS does not show ("doubtful"): copy says NOT_SHOWN, code 1.  And "verify" afterwards?
W = newdir('n30', SCR + '/new'); R = random.Random(30); src, dst, log = W + '/src', W + '/dst', W + '/log'
put(src, 'Reel/a.mov', R.randbytes(1000)); put(src, 'Reel/b.mov', R.randbytes(1000))
info = plistlib.loads(subprocess.run(['/usr/sbin/diskutil', 'info', '-plist', '/System/Volumes/Data'], stdout=subprocess.PIPE).stdout); mount = info['MountPoint']
top = os.path.realpath(src).lstrip('/')
rep = W + '/report.json'
json.dump(dict(volumeLabel='x', volumeBytes=1, volumeUUID=info['VolumeUUID'], createdAt='2026-12-01 10:10:10', skipForCopy=[], partlyOverwritten=[], doubtful=[top + '/Reel/a.mov', top + '/Reel/hidden film.mov', top + '/Old project/cut.mov']), open(rep, 'w'))
r = run(copy_args(src, dst, log, more=['--report', rep])); print('copy --verify --report:', brief(r)); print('   problems.tsv:', problems(log)); print('   result.json:', result(log))
r = run(['verify', dst, '--log', log]); print('verify: rc=%d %s' % (r.rc, r.out.strip()))
r = run(['verify', dst, '--log', log, '--fresh']); print('verify --fresh: rc=%d %s' % (r.rc, r.out.strip()))
