# A disk (or its driver) that answers every write with "interrupted" (EINTR): reading gives up after 1000 times, writing never does.
#   cd / && /usr/bin/python3 -I m10_interrupted_writes.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
import signal
def play(c, root, op):
    e = {k: v for k, v in os.environ.items() if not k.startswith('FX')}
    e.update(DYLD_INSERT_LIBRARIES=LIB, FX_ROOTS='src=%s;dst=%s;log=%s' % (c.src, c.dst, c.log), FX='op=%s,root=%s,count=-1,err=4' % (op, root), FX_LOG=c.b + '/fx.log')
    p = subprocess.Popen([EXE, 'copy', c.src, c.dst, '--log', c.log], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e, cwd='/'); t = time.time()
    try: p.wait(40); print('   %s on %s answers EINTR for ever: ends by itself after %.0f s with code %d' % (op, root, time.time() - t, p.returncode)); return
    except subprocess.TimeoutExpired: pass
    cpu = subprocess.run(['ps', '-o', 'time=,%cpu=', '-p', str(p.pid)], stdout=subprocess.PIPE).stdout.decode().split()
    p.send_signal(signal.SIGTERM); time.sleep(3); a = p.poll(); p.send_signal(signal.SIGINT); time.sleep(3); b = p.poll()
    print('   %s on %s answers EINTR for ever: still running after 40 s (cpu time %s, %s %%); ended by SIGTERM: %s; by SIGINT after it: %s' % (op, root, cpu[0], cpu[1], a is not None, b is not None))
    if b is None: p.kill(); p.wait()
c = Case('eintr_write'); c.put('DCIM/clip.mov', data(1, 5000)); play(c, 'dst', 'pwrite')
c = Case('eintr_read'); c.put('DCIM/clip.mov', data(1, 5000)); play(c, 'src', 'pread')
