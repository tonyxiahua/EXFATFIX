import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
rnd = random.Random(107)
# R07a: files that could not be opened in run 1, the folder looks empty in run 2
W = place('r07a'); src, dst, log = W + '/src', W + '/dst', W + '/log'
for i in range(3): wr(src + '/D/v%d.mov' % i, rnd.randbytes(200_000))
wr(src + '/t.txt', b't'); r = copy(src, dst, log, 'open|p=/src/D/v|err=5'); say('R07a run 1', brief(r)); say('  ', [x for x in problems(log) if 'same_disk' not in x])
r = copy(src, dst, log, 'readdir|end=/src/D|eof=1'); say('     run 2 (readdir of D gives nothing)', brief(r)); say('  ', problems(log), result(log)); say('   manifest GONE', [l for l in manifest(log) if l.startswith('GONE')]); say('   log of run 2 about D:', [l[20:] for l in logtext(log) if '/D' in l or 'v0' in l or 'GONE' in l][:5]); v = verify(dst, log); say('   verify rc', v.rc, v.out.strip()); say('   in the copy', tree(dst)); v = verify(dst, log, True); say('   verify --fresh rc', v.rc, v.out.strip())
# R07a2: control: in run 2 the folder cannot be listed at all
W = place('r07a2'); src, dst, log = W + '/src', W + '/dst', W + '/log'; [wr(src + '/D/v%d.mov' % i, rnd.randbytes(200_000)) for i in range(3)]; r = copy(src, dst, log, 'open|p=/src/D/v|err=5'); r = copy(src, dst, log, 'opendir|end=/src/D|err=5'); say('R07a2 control, D unreadable in run 2', brief(r)); say('  ', [x for x in problems(log) if 'same_disk' not in x])
# R07a3: the whole folder D is not in its parent's listing any more
W = place('r07a3'); src, dst, log = W + '/src', W + '/dst', W + '/log'; [wr(src + '/D/v%d.mov' % i, rnd.randbytes(200_000)) for i in range(3)]; wr(src + '/t.txt', b't'); r = copy(src, dst, log, 'opendir|end=/src/D|err=5'); say('R07a3 run 1', brief(r)); os.rename(src + '/D', W + '/D_away'); r = copy(src, dst, log); say('   run 2, folder D (unreadable in run 1) is not listed any more', brief(r)); say('  ', problems(log), result(log))
# R07b: in one run: pass 1 EIO, pass 2 empty
W = place('r07b'); src, dst, log = W + '/src', W + '/dst', W + '/log'; [wr(src + '/D/v%d.mov' % i, rnd.randbytes(200_000)) for i in range(3)]; wr(src + '/t.txt', b't')
r = copy(src, dst, log, ['opendir|end=/src/D|err=5|max=1', 'readdir|end=/src/D|eof=1']); say('R07b one run: pass 1 EIO, pass 2 empty', brief(r)); say('  ', problems(log), result(log), errors(log)); say('   in the copy', tree(dst), os.listdir(dst)); v = verify(dst, log); say('   verify rc', v.rc, v.out.strip())
# and files that a complete copy has, which vanish from the source later (control: nothing to say?)
W = place('r07c'); src, dst, log = W + '/src', W + '/dst', W + '/log'; [wr(src + '/D/v%d.mov' % i, rnd.randbytes(200_000)) for i in range(3)]; r = copy(src, dst, log); r = copy(src, dst, log, 'readdir|end=/src/D|eof=1'); say('R07c complete copy, D empty in run 2', brief(r), problems(log))
say(W)
