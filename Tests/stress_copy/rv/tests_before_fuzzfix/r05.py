import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); exec(open(C + '/vol.py').read())
# R05, R33..R37: small images with one kind of damage each; what check, extract (with the list of a finished copy that lacks files) and their exit codes say
W = place('r05', True); rnd = random.Random(105)
def chk(name):
    r = go(['check', '%s/%s.img' % (W, name), '--json', '%s/%s.json' % (W, name)]); j = json.loads(rd('%s/%s.json' % (W, name))); c = j['consistency']
    say('   check rc', r.rc, '|', r.out.split('\n')[0], '| level', j['verdict']['level'], '| files', j['totals']['files'], '| unreadFolders', j['unreadFolders'], '| walk', [(p['kind'], p['path'], p['detail'][:70]) for p in j['walkProblems']][:3], '| chain', c['chainProblems'][:2], '| crosslinked', c['crosslinkedClusters'], '| unclaimed', j['unclaimedBytes'], '| advice', j['verdict']['actions'][:1]); return j
def copied(name, have):
    L = '%s/%s_clog' % (W, name); os.makedirs(L)
    with open(L + '/copy.manifest.tsv', 'w') as f:
        f.write('status\tsize\tmtime\tbirthtime\tsrc_ino\tsha256\trelpath\tdst_relpath\tdst_mtime\tbad_bytes\n')
        for p, n in have: f.write('OK\t%d\t1700000000\t1700000000\t9\t%s\t%s\t%s\t1700000000.000\t0\n' % (n, '0' * 64, p, p))
    json.dump(dict(finished=True, code=0, problems=0, when=''), open(L + '/copy.result.json', 'w')); return L + '/copy.manifest.tsv'
def ext(name, have, inj=None):
    r = go(['extract', '%s/%s.img' % (W, name), '%s/%s_out' % (W, name), '--log', '%s/%s_log' % (W, name), '--copied', copied(name, have)], inj); say('   extract --copied rc', r.rc, '|', r.out.strip().split('\n')[-1], '|', problems('%s/%s_log' % (W, name), 'extract')[:4], '| files there', len(tree('%s/%s_out' % (W, name)))); return r
CS = 32768
# 1 folder of 3 clusters, chain cut after the 1st (free entry) -> bad link
say('== 1 folder chain cut (bad link)'); v = Vol(W + '/a.img'); inside = b''.join(v.file('c%03d.mov' % i, rnd.randbytes(3000)) for i in range(700)); e = v.folder('DCIM', inside); v.fat(v.last, 0); v.root(e, v.file('z.mov', b'z' * 9000)); v.done(); chk('a'); ext('a', [('z.mov', 9000)])
# 2 two files on the same clusters, and a file whose chain is cut
say('== 2 two files share clusters; a third has a cut chain'); v = Vol(W + '/b.img'); d = rnd.randbytes(90_000); c = v.take(3); v.put(c, d); v.root(ent('a.mov', cluster=c, size=90_000), ent('b.mov', cluster=c, size=90_000)); e = v.file('c.mov', rnd.randbytes(150_000), chain=True); v.fat(v.last + 1, 0); v.root(e); v.done(); chk('b'); ext('b', [])
# 3 entry set with a wrong checksum
say('== 3 entry set of one file has a wrong checksum'); v = Vol(W + '/c.img'); v.root(v.file('good.mov', rnd.randbytes(50_000)), v.file('hurt.mov', rnd.randbytes(60_000), spoil=0x0101)); v.done(); chk('c'); ext('c', [('good.mov', 50_000)])
# 4 chain of the root folder cut
say('== 4 root folder of 2 clusters, chain cut after the 1st'); v = Vol(W + '/d.img', rootclusters=2); v.root(*[v.file('r%04d.jpg' % i, rnd.randbytes(500)) for i in range(500)]); v.fat(v.rootc, 0); v.done(); chk('d'); ext('d', [('r%04d.jpg' % i, 500) for i in range(340)])
# 5 chain of a file runs in a circle
say('== 5 a file whose chain runs in a circle'); v = Vol(W + '/e.img'); d = rnd.randbytes(5 * CS); e = v.file('loop.mov', d, chain=True); v.fat(v.last + 2, v.last); v.root(e); v.done(); chk('e'); ext('e', []); x = rd(W + '/e_out/loop.mov'); say('   content right:', x == d, '; clusters 4-5 are a repeat of 1-2:', x[3 * CS:5 * CS] == d[:2 * CS]); v5 = verify(W + '/e_out', W + '/e_log', extra=None) if False else go(['verify', W + '/e_out', '--log', W + '/e_log', '--tag', 'extract']); say('   verify rc', v5.rc, v5.out.strip())
# 6 one zeroed sector in the middle of a folder
say('== 6 one sector of zeros inside a folder'); v = Vol(W + '/f.img'); one = b''.join(v.file('p%02d.jpg' % i, rnd.randbytes(2000)) for i in range(60)); z = bytearray(one); z[1536:2048] = bytes(512); v.root(v.folder('Wedding', bytes(z))); v.done(); chk('f'); ext('f', [])
# 7 the chain of a folder has an end mark before its recorded size
say('== 7 folder: 3 clusters by its size, end mark after the 1st'); v = Vol(W + '/g.img'); inside = b''.join(v.file('c%03d.mov' % i, rnd.randbytes(300)) for i in range(700)); e = v.folder('DCIM', inside); v.fat(v.last, 0xFFFFFFFF); v.root(e); v.done(); chk('g'); ext('g', [])
say(W)
