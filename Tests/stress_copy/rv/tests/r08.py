import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
rnd = random.Random(108)
def stopped(name, n=96):
    W = place(name); src, dst, log = W + '/src', W + '/dst', W + '/log'; g = wr(src + '/DCIM/big.mov', rnd.randbytes(n << 20)); wr(src + '/t.txt', b't')
    p = start(['copy', src, dst, '--log', log, '--speed', 'full'], ['pread|p=/src/DCIM/big.mov|a=%d|b=%d|ms=1200' % (64 << 20, n << 20)]); t = time.time()
    while time.time() - t < 30:
        time.sleep(0.05)
        try:
            if rd(log + '/copy.partial/' + os.listdir(log + '/copy.partial')[0]).count(b'\n') >= 7: break
        except (OSError, IndexError): pass
    p.send_signal(signal.SIGTERM); p.communicate(); part = dst + '/DCIM/big.mov.exfatdoctor_partial'
    say(name, 'stopped rc', p.returncode, '| partial', os.path.exists(part) and os.path.getsize(part) >> 20, 'MiB | record lines', rd(log + '/copy.partial/' + os.listdir(log + '/copy.partial')[0]).count(b'\n') - 1); return W, src, dst, log, g, part
# R08: next run cannot open the source file
W, src, dst, log, g, part = stopped('r08a'); r = copy(src, dst, log, 'open|p=/src/DCIM/big.mov|err=5'); say('   run 2: open EIO', brief(r)); say('  ', [x for x in problems(log) if 'same_disk' not in x], '| partial there:', os.path.exists(part), '| records', os.listdir(log + '/copy.partial'), '| log', [l[20:] for l in logtext(log) if 'big.mov' in l])
# variant: open works, fstat fails / stat of the file fails
W, src, dst, log, g, part = stopped('r08b'); r = copy(src, dst, log, 'lstat|p=/src/DCIM/big.mov|err=5'); say('   run 2: lstat EIO', brief(r), '| partial there:', os.path.exists(part), os.listdir(log + '/copy.partial'))
# variant: 1st pass open fails, 2nd pass fine (a moment of trouble)
W, src, dst, log, g, part = stopped('r08c'); r = copy(src, dst, log, 'open|p=/src/DCIM/big.mov|err=5|max=1'); say('   run 2: open EIO only once', brief(r), '| resumed?', [l[20:] for l in logtext(log) if 'resuming' in l or 'starting it again' in l], '| right', os.path.exists(dst + '/DCIM/big.mov') and rd(dst + '/DCIM/big.mov') == g)
# R09: next run does not show the file at all
W, src, dst, log, g, part = stopped('r09a'); os.rename(src + '/DCIM/big.mov', W + '/away.mov'); r = copy(src, dst, log); say('R09 run 2: file not shown', brief(r)); say('  ', problems(log), result(log), '| tree', tree(dst), '| log about it', [l[20:] for l in logtext(log) if 'big.mov' in l], '| records', os.listdir(log + '/copy.partial')); v = verify(dst, log); say('   verify rc', v.rc, v.out.strip())
# R09b: small file, stop before it, not shown later: is anything known about files never reached? (control)
say(W)
