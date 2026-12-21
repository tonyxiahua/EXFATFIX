# output read by a program that closes the pipe, stdout/stderr closed or full, no terminal
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('m01', SCR); src = d + '/src'
for i in range(400): put(src, 'd%d/f%03d.txt' % (i // 50, i), b'abc' * 20)
def sh(what, cmd, n=[0]):
    n[0] += 1; t, l = d + '/dst%d' % n[0], d + '/log%d' % n[0]
    c = cmd.replace('EXE', EXE).replace('ARGS', 'copy %s %s --log %s --speed full --verify' % (src, t, l))
    t0 = time.time(); p = subprocess.Popen(['/bin/zsh', '-c', c], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=PLAIN, cwd='/'); r = finish(p, t0, 60)
    ok = compare(src, t) if os.path.exists(t) else ['no copy']
    print('%-44s rc %s%s  %.1f s  copy %s  result %s' % (what, r.rc, ' HUNG' if r.hung else '', r.secs, 'complete' if not ok else 'NOT complete (%d)' % len(ok), result(l)))
    print('       out %r err %r' % (r.out[-160:], r.err[-200:]))
    if os.path.exists(l):
        odd = [f for f in os.listdir(l) if f.endswith('.tsv') and any(x in get(l + '/' + f) for x in (b'"event"', b'WARNING', b'FINISHED', b'copy:'))]
        if odd: print('       OUTPUT IN A LIST:', odd, get(l + '/' + odd[0])[:300])
        v = check(t, l); print('       verify alone rc', v.rc)
        r2 = new(src, t, l); print('       again: %s, then %s' % (brief(r2)[:120], 'complete' if not compare(src, t) else 'NOT complete'))
sh('| head -1', 'EXE ARGS | head -1; echo status $pipestatus')
sh('--progress-json | head -1', 'EXE ARGS --progress-json | head -1; echo status $pipestatus')
sh('| true', 'EXE ARGS | true; echo status $pipestatus')
sh('--progress-json | true', 'EXE ARGS --progress-json | true; echo status $pipestatus')
sh('stdout closed (>&-)', 'EXE ARGS >&-; echo status $?')
sh('stdout and stderr closed', 'EXE ARGS >&- 2>&-; echo status $?')
sh('stdin, stdout, stderr closed', 'EXE ARGS <&- >&- 2>&-; echo status $?')
sh('json, stdout closed', 'EXE ARGS --progress-json >&-; echo status $?')
sh('json, all three closed', 'EXE ARGS --progress-json <&- >&- 2>&-; echo status $?')
sh('stdout to /dev/null', 'EXE ARGS > /dev/null; echo status $?')
sh('stderr to a closed pipe', 'EXE ARGS 2> >(true); echo status $?')
print(d)
