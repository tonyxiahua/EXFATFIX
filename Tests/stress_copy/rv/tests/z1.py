import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
rnd = random.Random(5)
say('== a) verify started with a wrong folder; then the next copy')
W = place('z1a', True); src, dst, log = W + '/src', W + '/dst', W + '/log'
for i in range(30): wr(src + '/D/f%02d.mov' % i, rnd.randbytes(200000))
r = copy(src, dst, log); say('  copy', brief(r))
os.makedirs(W + '/other'); v = verify(W + '/other', log); say('  verify OTHER FOLDER rc', v.rc, v.out.strip().split('\n')[-1])
r = copy(src, dst, log, verify=False); say('  next copy (nothing changed)', brief(r), '<- bytes read again', r.copied['bytesCopied'])
say('  [with --verify]'); v = verify(W + '/other', log); r = copy(src, dst, log); say('  ', brief(r), r.copied['bytesCopied'])
say('== a2) verify while the folder of the copy is renamed / the disk is mounted under another name')
os.rename(dst, W + '/dst_moved'); os.makedirs(dst); v = verify(dst, log); say('  verify on the empty folder rc', v.rc, v.out.strip().split('\n')[-1])
shutil.rmtree; os.rename(dst, W + '/dst_empty'); os.rename(W + '/dst_moved', dst); r = copy(src, dst, log, verify=False); say('  folder back in place; next copy', brief(r), 'bytes read again', r.copied['bytesCopied'])
say('== b) two cards copied without --verify at the same time into one folder (R19)')
W = place('z1b', True); a, b, dst = W + '/a', W + '/b', W + '/dst'
A = [rnd.randbytes(300000) for _ in range(120)]; B2 = [rnd.randbytes(300000) for _ in range(120)]
for i in range(120): wr(a + '/DCIM/C%04d.MP4' % i, A[i]); wr(b + '/DCIM/C%04d.MP4' % i, B2[i])
for t in range(4):
    d2 = dst + str(t); ps = [start(['copy', s, d2, '--log', W + '/log%s%d' % (n, t), '--speed', 'full']) for n, s in (('a', a), ('b', b))]; rcs = [p.wait() for p in ps]; [p.stdout.read() for p in ps]
    have = {h(os.path.join(x, f)) for x, _, fs in os.walk(d2) for f in fs}; la = sum(h(x) not in have for x in A); lb = sum(h(x) not in have for x in B2)
    ka = [l.split('\t')[0] for l in problems(W + '/loga%d' % t) if not l.startswith('same_disk')]; kb = [l.split('\t')[0] for l in problems(W + '/logb%d' % t) if not l.startswith('same_disk')]
    say('   round', t, 'rc', rcs, '| clips of card a that are nowhere', la, 'of card b', lb, '| problems/notes a', {k: ka.count(k) for k in set(ka)}, 'b', {k: kb.count(k) for k in set(kb)})
