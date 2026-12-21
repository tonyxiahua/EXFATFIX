import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
# R01: person puts the good file (same size, same date) where the copier left a damaged one
W = place('r01'); rnd = random.Random(101); src, dst, log = W + '/src', W + '/dst', W + '/log'
g1 = wr(src + '/A/clip.mov', rnd.randbytes(2_000_000)); g2 = wr(src + '/A/long.mov', rnd.randbytes(34 << 20)); wr(src + '/note.txt', b'n')
bad = ['pread|p=/src/A/clip.mov|a=8192|b=12288|err=5', 'pread|p=/src/A/long.mov|a=9437184|b=9441280|err=5']
r = copy(src, dst, log, bad); say('run 1', brief(r)); say('  ', problems(log))
for n, g in (('clip.mov', g1), ('long.mov', g2)):
    say('  ', n, 'in copy is the good one:', rd(dst + '/A/' + n) == g)
    wr(W + '/other/' + n, g); shutil.copy2(W + '/other/' + n, dst + '/A/' + n)
    say('   person repaired', n, ':', rd(dst + '/A/' + n) == g)
for k in (2,):
    r = copy(src, dst, log, bad); say('run', k, brief(r)); say('  ', problems(log))
say('   tree', tree(dst))
for n, g in (('clip.mov', g1), ('long.mov', g2)):
    say('  ', n, 'in copy is still the good one:', rd(dst + '/A/' + n) == g, '; good version anywhere in dst:', any(rd(os.path.join(a, f)) == g for a, _, fs in os.walk(dst) for f in fs))
say('   log lines naming a rename:', [l for l in logtext(log) if '改名' in l], ' errors kept_aside:', [l for l in errors(log) if 'kept_aside' in l])
# the same with the person's file dated differently (control)
W2 = place('r01b'); src, dst, log = W2 + '/src', W2 + '/dst', W2 + '/log'; g = wr(src + '/clip.mov', rnd.randbytes(2_000_000)); bad = ['pread|p=/src/clip.mov|a=8192|b=12288|err=5']
r = copy(src, dst, log, bad); wr(dst + '/clip.mov', g, 1700000600.0); r = copy(src, dst, log, bad); say('control, other date:', brief(r)); say('  ', problems(log), tree(dst))
# verify between the repair and the 2nd run: does that protect the file?
W3 = place('r01c'); src, dst, log = W3 + '/src', W3 + '/dst', W3 + '/log'; g = wr(src + '/clip.mov', rnd.randbytes(2_000_000)); bad = ['pread|p=/src/clip.mov|a=8192|b=12288|err=5']
r = copy(src, dst, log, bad); wr(dst + '/clip.mov', g); v = verify(dst, log); say('verify after repair: rc', v.rc, v.out.strip()); v = verify(dst, log, True); say('verify --fresh after repair: rc', v.rc, v.out.strip()); r = copy(src, dst, log, bad); say('run 2 after verify:', brief(r), problems(log), 'good kept:', rd(dst + '/clip.mov') == g, tree(dst))
say(W, W2, W3)
