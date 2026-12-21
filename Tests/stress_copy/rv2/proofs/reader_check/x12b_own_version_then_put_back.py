import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/reader_check/c.py')).read())
# C1, what its fix could break: the person has worked on the file in the COPY; on the source the folder is put back with the SAME content (another number).
LIB = BASE + '/lib/libfx2.dylib'
for noticed in (True, False):
  for base, fs, pretend in ((SCR, 'APFS', None), (None, 'HFS+', None), (SCR, 'exFAT (pretended)', 'exfat')):
      W = newdir('x12', base); R = random.Random(12); src, dst, log = W + '/disk', W + '/copy', W + '/log'
      for n, d in (('cut.prproj', b'project 1\n' * 500), ('b.mov', R.randbytes(40000))): os.utime(put(src, 'Day/' + n, d), (1.7e9, 1.7e9))
      env = lambda: env_for(None, None, {'src': src, 'dst': dst, 'log': log}, extra={'FX_PRETEND_SRC': pretend} if pretend else None)
      a = run(copy_args(src, dst, log), env()); time.sleep(2.2); c = dst + '/Day/cut.prproj'; open(c, 'wb').write(b'project 2, my work\n' * 400); mine = sha(c)
      b0 = run(copy_args(src, dst, log), env()) if noticed else None; print(fs, 'noticed before' if noticed else 'NOT noticed before', '| the person worked on cut.prproj in the copy:', brief(b0) if b0 else '-', [x[0] for x in problems(log) if x[0] not in ('same_disk', 'exfat_over_16tib')], '| my work at its name:', sha(c) == mine)
      os.rename(src + '/Day', W + '/Day old'); subprocess.run(['/usr/bin/ditto', W + '/Day old', src + '/Day'], check=True)
      for n in (3, 4):
          r = run(copy_args(src, dst, log), env()); print('    the folder put back on the source, same content; copy %d: %s\n       said: %s\n       my work is at its name: %s; my work is: %s; in the copy: %s' % (n, brief(r), [x[:2] for x in problems(log) if x[0] not in ('same_disk', 'exfat_over_16tib')], sha(c) == mine, contents(dst).get(mine), tree(dst)))
