# a first copy that met trouble (made by 1.2.1, the two Python tools, 1.2.2), gone on with by 1.2.2, with and without changes in between
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
only = sys.argv[1:]
d = newdir('i01', SCR)
K = 1000
def blob(seed, n=200 * K): return bytes(random.Random(seed).randrange(256) for _ in range(1000)) * (n // 1000)
def make_src(w):
    s = w + '/src'
    for i, nm in enumerate(['good', 'damaged', 'noopen', 'plain', 'other']): put(s, 'film/%s.mov' % nm, blob(i), mtime=1_700_000_000 + i * 100)
    put(s, 'noread/inner.mov', blob(9)); put(s, 'noread/deep/x.txt', b'x' * 50); put(s, 'film/empty.txt', b'')
    return s
FX = 'op=pread,path=/src/film/damaged.mov,from=65536,to=81920,err=5'
MAKERS = {
    '1.2.1': lambda s, t, l: old(s, t, l, env=env_for(FX, None, dict(src=s, dst=t, log=l))),
    '1.2.1nv': lambda s, t, l: old(s, t, l, verify=False, env=env_for(FX, None, dict(src=s, dst=t, log=l))),
    'py1': lambda s, t, l: py(PY1, s, t, l, ['--tag', 'copy']),
    'py2': lambda s, t, l: py(PY2, s, t, l, ['--tag', 'copy']),
    '1.2.2': lambda s, t, l: new(s, t, l, env=env_for(FX, None, dict(src=s, dst=t, log=l))),
}
def heal(s): os.chmod(s + '/film/noopen.mov', 0o644); os.chmod(s + '/noread', 0o755)
def ch_none(s, t): pass
def ch_heal(s, t): heal(s)
def ch_newer(s, t): heal(s); [put(s, 'film/%s.mov' % n, blob(50), mtime=1_700_500_000) for n in ('damaged', 'noopen', 'good')]
def ch_newer_small(s, t): heal(s); [put(s, 'film/%s.mov' % n, blob(51, 5000), mtime=1_700_500_000) for n in ('damaged', 'noopen', 'good')]
def ch_gone(s, t):
    heal(s); os.makedirs(s + '_away', exist_ok=True)
    for n in ('film/damaged.mov', 'film/noopen.mov', 'film/good.mov', 'noread'): os.rename(s + '/' + n, s + '_away/' + n.replace('/', '_'))
def ch_renamed(s, t):
    heal(s)
    for n in ('damaged', 'noopen', 'good'): os.rename(s + '/film/%s.mov' % n, s + '/film/%s renamed.mov' % n)
    os.rename(s + '/noread', s + '/noread renamed')
def ch_folder_renamed(s, t): heal(s); os.rename(s + '/film', s + '/Film 2')
def ch_copy_edited(s, t): heal(s); [wr(t + '/film/%s.mov' % n, b'edited by the person ' * 200) for n in ('damaged', 'good')]
def ch_copy_gone(s, t): heal(s); os.makedirs(t + '_away', exist_ok=True); [os.rename(t + '/film/%s.mov' % n, t + '_away/%s' % n) for n in ('damaged', 'good') if os.path.exists(t + '/film/%s.mov' % n)]
def ch_to_folder(s, t): heal(s); [(os.rename(s + '/film/%s.mov' % n, s + '/../%s.was' % n), put(s, 'film/%s.mov/inside.txt' % n, b'now a folder')) for n in ('damaged', 'good')]
def ch_folder_to_file(s, t): heal(s); os.rename(s + '/noread', s + '/../noread.was'); put(s, 'noread', b'now a file')
CH = dict(none=ch_none, heal=ch_heal, newer=ch_newer, newer_small=ch_newer_small, gone=ch_gone, renamed=ch_renamed, folder_renamed=ch_folder_renamed, copy_edited=ch_copy_edited, copy_gone=ch_copy_gone, to_folder=ch_to_folder, folder_to_file=ch_folder_to_file)
for mk, maker in MAKERS.items():
    for cn, change in CH.items():
        if only and mk not in only and cn not in only: continue
        w = newdir('w_%s_%s' % (mk, cn), BASE if '--hfs' in sys.argv else d)
        s = make_src(w); t, l = w + '/dst', w + '/log'
        os.chmod(s + '/film/noopen.mov', 0); os.chmod(s + '/noread', 0)
        r1 = maker(s, t, l)
        before = {k: v for k, v in contents(t).items()} if os.path.exists(t) else {}
        change(s, t)
        edited = contents(t)
        r2 = new(s, t, l); tr2 = truth(s, t, l, r2) if cn != 'none' else None
        lost = [v for k, v in edited.items() if k not in contents(t)]
        p2 = [q for q in probs(l) if q[0] != 'same_disk']
        v2 = check(t, l)
        r3 = new(s, t, l); tr3 = truth(s, t, l, r3) if cn != 'none' else None
        p3 = [q for q in probs(l) if q[0] != 'same_disk']
        ex = extra(s, t)
        print('%-8s %-14s 1st rc %s | 2nd %s | verify %s | 3rd rc %s' % (mk, cn, r1.rc, brief(r2)[:170], v2.rc, r3.rc), flush=True)
        for n_, x in (('COMPLAINT 2nd', tr2), ('COMPLAINT 3rd', tr3), ('LOST', lost), ('EXTRA', ex)):
            if x: print('        %s %s' % (n_, str(x)[:420]))
        if p2: print('        problems 2nd', [(a, b[:60], c) for a, b, c in p2[:7]])
        if p3 and p3 != p2: print('        problems 3rd', [(a, b[:60], c) for a, b, c in p3[:7]])
        try: heal(s)
        except OSError: pass
print(d)
