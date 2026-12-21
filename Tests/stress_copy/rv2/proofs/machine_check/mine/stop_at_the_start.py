# Stop while the program is still being set up (Copier.init): the forced end after 15 s (endSoonAfterStop) is only arranged afterwards.
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
def play(name, rule, what='copy'):
    c = Case(name); c.put('DCIM/clip.mov', data(1, 5000))
    if what == 'verify': c.run('copy', quiet=True)
    e = {k: v for k, v in os.environ.items() if not k.startswith('FX')}
    e.update(DYLD_INSERT_LIBRARIES=LIB, FX_ROOTS='src=%s;dst=%s;log=%s' % (c.src, c.dst, c.log), FX=rule, FX_LOG=c.b + '/fx.log')
    a = [EXE, 'copy', c.src, c.dst, '--log', c.log, '--verify', '--progress-json'] if what == 'copy' else [EXE, 'verify', c.dst, '--log', c.log, '--progress-json']
    p = subprocess.Popen(a, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e, cwd='/')
    time.sleep(3); print('   %s, %s: after 3 s still running: %s' % (what, rule, p.poll() is None)); t = time.time(); p.send_signal(signal.SIGTERM)
    try: p.wait(70); print('   Stop (one SIGTERM): the program ended %.1f s later, code %d' % (time.time() - t, p.returncode))
    except subprocess.TimeoutExpired: print('   Stop: still running 70 s later'); p.kill(); p.wait()
play('stop0_first_look_hangs', 'op=*,root=src,nth=1,delay=45000,err=0')
play('stop1_list_hangs', 'op=open,root=log,ends=.manifest.tsv,count=1,delay=45000,err=0')
play('stop2_in_the_middle', 'op=pread,root=src,ends=clip.mov,count=1,delay=45000,err=0')
