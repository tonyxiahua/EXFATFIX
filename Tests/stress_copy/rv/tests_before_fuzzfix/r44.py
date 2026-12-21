import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
import re
HEAD = 'status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\tdst_mtime\tbad_bytes\n'
W = place('r44'); os.makedirs(W + '/dst'); wr(W + '/dst/one.txt', b'1')
def timed(args, env=None):
    e = dict(os.environ)
    if env: e.update(env); e['DYLD_INSERT_LIBRARIES'] = LIB
    t = time.time(); p = subprocess.run(['/usr/bin/time', '-l', EXE] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e); s = p.stderr.decode(); n = p.stdout.count(b'\n')
    return p.returncode, int(re.search(r'(\d+)\s+maximum resident', s).group(1)) / 1e6, int(re.search(r'(\d+)\s+peak memory footprint', s).group(1)) / 1e6, n, time.time() - t
say('verify of a list whose files are all missing (one log event per file)')
for n in (1000, 100_000, 300_000):
    L = '%s/log%d' % (W, n); os.makedirs(L)
    with open(L + '/copy.manifest.tsv', 'w') as f:
        f.write(HEAD)
        for i in range(n): f.write('OK\t1000\t1700000000\t1700000000\t%d\t%s\tDCIM/100/C%07d.MP4\tDCIM/100/C%07d.MP4\t1700000000.000\t0\n' % (i, 'a' * 64, i, i))
    for js in (False, True):
        rc, rss, peak, ev, s = timed(['verify', W + '/dst', '--log', L, '--fresh'] + (['--progress-json'] if js else [])); say('   %7d files, json=%-5s rc %d: max RSS %6.0f MB, peak footprint %6.0f MB, %d output lines, %.0f s' % (n, js, rc, rss, peak, ev, s))
say(W)
