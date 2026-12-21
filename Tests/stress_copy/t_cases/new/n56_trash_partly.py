import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# p39: macOS shows only this person's part of the disk's Trash: how many files of it are in the copy (trashCopied); nil if all could be seen
W = newdir('n56'); R = random.Random(56); src, dst, log = W + '/src', W + '/dst', W + '/log'; me = str(os.getuid())
for p in ['clip.mov', '.Trashes/%s/mine.mov' % me, '.Trashes/%s/Old/mine2.mov' % me, '.Trashes/%s/.DS_Store' % me, '.Trashes/777/hers.mov']: put(src, p, R.randbytes(20_000))
os.symlink('mine.mov', src + '/.Trashes/%s/link' % me)
roots = dict(src=src, dst=dst, log=log); bad = []
def go(name, fx, want, extra=()):
    r = run(copy_args(src, dst, log) + list(extra), env_for(fx, roots=roots, log=W + '/fx.log') if fx else None); s = r.last('copied'); res = json.load(open(log + '/copy.result.json'))
    got = s.get('trashCopied'); ok = got == want; bad.append(name) if not ok else None
    print('%-58s rc=%s trashUnread=%s trashCopied=%s %s' % (name, r.rc, s.get('trashUnread'), got, '' if ok else '<<<<<< wanted %s' % want), [x[:2] for x in problems(log) if x[0] != 'same_disk'])
HIDE = 'op=opendir,ends=/.Trashes,err=1'
go('only the own part can be seen', HIDE, 3)
go('again', HIDE, 3)
os.rename(src + '/.Trashes/%s/Old' % me, W + '/taken'); go('the person has emptied a part of the Trash', HIDE, 2)
go('nothing can be seen', HIDE + ';op=opendir,ends=/.Trashes/%s,err=1' % me, None)
go('all can be seen', None, None)
go('without the Trash', HIDE, None, ['--no-trash'])
print('WRONG:' if bad else 'all right', bad)
