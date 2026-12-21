# N7: does Stop end a copy whose disk answers every write with EINTR?  The reviewer waited 3 + 3 s after the signals; main.swift ends the program 15 s after a stop.
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
def play(c, root, op, extra=''):
    e = {k: v for k, v in os.environ.items() if not k.startswith('FX')}
    e.update(DYLD_INSERT_LIBRARIES=LIB, FX_ROOTS='src=%s;dst=%s;log=%s' % (c.src, c.dst, c.log), FX='op=%s,root=%s,count=-1,err=4%s' % (op, root, extra), FX_LOG=c.b + '/fx.log')
    p = subprocess.Popen([EXE, 'copy', c.src, c.dst, '--log', c.log, '--verify', '--progress-json'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e, cwd='/')
    time.sleep(6); print('   %s on %s answers EINTR for ever: after 6 s still running: %s' % (op, root, p.poll() is None))
    t = time.time(); p.send_signal(signal.SIGTERM)                       # what the Stop button of the app sends
    try: p.wait(40); print('   Stop (one SIGTERM): the program ended %.1f s later, code %d' % (time.time() - t, p.returncode))
    except subprocess.TimeoutExpired: print('   Stop: still running 40 s later'); p.kill(); p.wait()
    print('   last lines: %s' % p.stdout.read().decode('utf-8', 'replace').splitlines()[-2:])
c = Case('n7_pwrite'); c.put('DCIM/clip.mov', data(1, 5000)); play(c, 'dst', 'pwrite')
c.run('copy'); print('   the next run, the disk is all right: the copy is the same: %s' % (rd(c.dst + '/DCIM/clip.mov') == data(1, 5000)))
c = Case('n7_list'); c.put('DCIM/clip.mov', data(1, 5000)); play(c, 'log', 'write', ',ends=manifest.tsv')
