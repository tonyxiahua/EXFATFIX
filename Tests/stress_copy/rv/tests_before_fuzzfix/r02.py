import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read())
rnd = random.Random(102)
def anywhere(d, g): return [os.path.relpath(os.path.join(a, f), d) for a, _, fs in os.walk(d) for f in fs if rd(os.path.join(a, f)) == g]
def case(name, rel, first, t1, second, t2, fresh_inode):
    W = place('r02_' + name); src, dst, log = W + '/src', W + '/dst', W + '/log'; p = src + '/' + rel
    wr(p, first, t1); wr(src + '/x.txt', b'x'); r = copy(src, dst, log)
    if fresh_inode: os.rename(p, W + '/away'); wr(p, second, t2)
    else:
        with open(p, 'r+b') as f: f.truncate(len(second))
        os.utime(p, (t2, t2))
    r2 = copy(src, dst, log)
    say('==', name, '| run 1 rc', r.rc, '| run 2', brief(r2)); say('   tree', tree(dst), '| complete first version still at:', anywhere(dst, first), '| second version at:', anywhere(dst, second))
    say('   problems', [x for x in problems(log) if 'same_disk' not in x], '| log', [l[20:] for l in logtext(log) if os.path.basename(rel) in l], '| errors', [l for l in errors(log) if os.path.basename(rel) in l])
a = rnd.randbytes(3_000_000); b = rnd.randbytes(36 << 20)
case('cut_small', 'D/c.mov', a, 1700000000, a[:1 << 20], 1700000000, False)
case('cut_large', 'D/l.mov', b, 1700000000, b[:9 << 20], 1700000000, False)
case('older', 'p.prproj', a, 1700000000, rnd.randbytes(20_000), 1600000000, True)
case('newer_same_name_other_clip', 'DCIM/C0001.MP4', a, 1764500000, rnd.randbytes(900_000), 1764600000, True)
case('same_size_newer', 'p2.doc', a, 1700000000, rnd.randbytes(3_000_000), 1700009999, True)
