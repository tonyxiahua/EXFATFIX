# very long names, paths beyond 1024 bytes, 200 folders deep, missing permissions
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
hfs = '--hfs' in sys.argv
d = newdir('n01', BASE if hfs else SCR)
def deep(root, parts, files):
    """makes the folders one in the other (by descriptors: the path may be longer than the system allows)"""
    fd = os.open(root, os.O_RDONLY)
    for p in parts:
        try: os.mkdir(p, dir_fd=fd)
        except FileExistsError: pass
        n = os.open(p, os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd); os.close(fd); fd = n
    for name, data in files:
        f = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644, dir_fd=fd); os.write(f, data); os.close(f)
    os.close(fd)
def listing(root):
    out = {}
    def go(fd, rel):
        for n in os.listdir(fd):
            st = os.stat(n, dir_fd=fd, follow_symlinks=False); r = rel + [n]
            if stat.S_ISDIR(st.st_mode):
                try: g = os.open(n, os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
                except OSError as e: out['/'.join(r)] = 'dir ' + str(e.errno); continue
                go(g, r); os.close(g); out['/'.join(r)] = 'dir'
            else:
                try: f = os.open(n, os.O_RDONLY, dir_fd=fd)
                except OSError as e: out['/'.join(r)] = 'file ' + str(e.errno); continue
                h = hashlib.sha256()
                while True:
                    b = os.read(f, 1 << 20)
                    if not b: break
                    h.update(b)
                os.close(f); out['/'.join(r)] = (st.st_size, h.hexdigest()[:12])
    fd = os.open(root, os.O_RDONLY); go(fd, []); os.close(fd)
    return {unicodedata.normalize('NFC', k): v for k, v in out.items()}
import unicodedata
sys.setrecursionlimit(5000)
def case(what, build, runs=2, change=None):
    w = newdir('w', d); s = w + '/src'; os.makedirs(s)
    try: build(s)
    except OSError as e: print('%-46s cannot be made here: %s' % (what, str(e)[:90])); return
    a = listing(s)
    r = new(s, w + '/dst', w + '/log', timeout=200); b = listing(w + '/dst') if os.path.exists(w + '/dst') else {}
    miss = [k for k in a if a[k] != b.get(k)]
    ps = [q for q in probs(w + '/log') if q[0] != 'same_disk']
    print('%-46s %s   %d items, longest path %d bytes, missing or different %d' % (what, brief(r)[:170], len(a), max(len((s + '/' + k).encode()) for k in a), len(miss)))
    if miss: print('       e.g.', [(len(k.encode()), a[k], b.get(k)) for k in miss[:4]])
    if ps: print('       problems', [(x, y[:90], len(z), z[:40]) for x, y, z in ps[:4]])
    if r.rc in (0, 1):
        v = check(w + '/dst', w + '/log')
        if change: change(s)
        a = listing(s)
        r2 = new(s, w + '/dst', w + '/log', timeout=200); b = listing(w + '/dst'); miss = [k for k in a if a[k] != b.get(k)]
        p2 = [q for q in probs(w + '/log') if q[0] != 'same_disk']
        print('       verify alone rc %s | again %s missing %d %s' % (v.rc, brief(r2)[:150], len(miss), [(x, y[:80], z[:30]) for x, y, z in p2[:3]] if p2 else ''))
L = '长' * 255; A = 'n' * 251 + '.mov'; E = '\U0001F3AC' * 127 + 'x'
case('names of 255 letters', lambda s: [put(s, A, b'1' * 5000), put(s, 'x/' + A, b'2')])
case('names of 255 Chinese letters (765 bytes)', lambda s: [put(s, L, b'1' * 5000), put(s, L[:-4] + '.mov', b'2'), os.makedirs(s + '/' + L[:-1] + 'd'), put(s + '/' + L[:-1] + 'd', 'in.txt', b'3')])
case('names of 127 emoji', lambda s: [put(s, E, b'1' * 5000)])
def newer(names): return lambda s: [put(s, n, b'a newer one, smaller', mtime=1_700_900_000) for n in names]
case('long names, then a newer version', lambda s: [put(s, L[:-4] + '.mov', b'1' * 5000), put(s, A, b'1' * 5000)], change=newer([L[:-4] + '.mov', A]))
case('a large file with 255 letters (33 MB)', lambda s: [put(s, L[:-4] + '.mov', os.urandom(1 << 20) * 33)])
case('path about 1000 bytes', lambda s: deep(s, ['o' * 100] * 7, [('f.txt', b'x' * 100), ('g' * 60, b'y')]))
case('path 1500 bytes', lambda s: deep(s, ['o' * 120] * 11, [('f.txt', b'x' * 100), ('second', b'z' * 5)]))
case('path 4000 bytes', lambda s: deep(s, ['o' * 200] * 19, [('f.txt', b'x' * 100)]))
case('200 deep, short names', lambda s: deep(s, ['d'] * 200, [('f.txt', b'x' * 100)]))
case('200 deep, 10 letters', lambda s: deep(s, ['ebene%05d' % i for i in range(200)], [('f.txt', b'x' * 100)]))
case('600 deep', lambda s: deep(s, ['d'] * 600, [('f.txt', b'x' * 100)]))
case('2000 deep', lambda s: deep(s, ['d'] * 2000, [('f.txt', b'x' * 100)]))
print(d)
