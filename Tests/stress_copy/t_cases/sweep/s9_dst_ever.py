import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/sweep/s.py')).read())
# the destination: from call n on every call fails for ever (disk gone / read-only / full), and: one item fails for ever at one kind of call.  Worlds on the fast scratch disk.
B0 = BASE; S = world(False); T = BASE + '/sweep_dst'; os.makedirs(T, exist_ok=True)
def sw(name, jobs, par=48):
    k = 1
    while os.path.exists('%s/sweep/%s_%d.jsonl' % (BASE, name, k)): k += 1
    name = '%s_%d' % (name, k); t0 = time.time()
    with concurrent.futures.ThreadPoolExecutor(par) as ex: res = list(ex.map(lambda a: one(name, a[0], S, a[1][0], a[1][1], base=T), enumerate(jobs, 1)))
    with open('%s/sweep/%s.jsonl' % (BASE, name), 'w') as f:
        for r in res: f.write(json.dumps(r, ensure_ascii=False) + '\n')
    rcs = {}
    for r in res: rcs[r['rc']] = rcs.get(r['rc'], 0) + 1
    print('=== %s: %d runs in %.0f s, exit codes %s, fault fired in %d, longest %.0f s' % (name, len(res), time.time() - t0, rcs, sum(bool(r['fired']) for r in res), max(r['secs'] for r in res))); sys.stdout.flush()
if 'from' in sys.argv: sw('dst_from', [('op=*,root=dst,nth=%d,count=100000,err=%d' % (k, e), None) for e in (EIO, EROFS, ENOSPC) for k in range(1, 238, 2)])
if 'item' in sys.argv:
    J = []
    for rel in ('a.txt', 'Reel/clip1.mov', 'Reel/clip2.mov', 'Reel/empty.txt', 'Reel/locked.txt', 'Reel/Day 2', 'Reel/Day 2/c.mov', 'Empty folder', 'Reel/link', '原盘废纸篓里的文件', '原盘废纸篓里的文件/501/deleted.mov', 'Reel'):
        for op in ('open', 'pwrite', 'rename', 'renamex_np', 'mkdir', 'lstat', 'opendir', 'symlink', 'setattrlist', 'setxattr', 'chmod', 'pread', 'fstat'):
            for e in (EACCES, EPERM, EIO, EINVAL): J.append(('op=%s,root=dst,path=/dst/%s,err=%d' % (op, rel, e), None))
    sw('dst_item', J)
