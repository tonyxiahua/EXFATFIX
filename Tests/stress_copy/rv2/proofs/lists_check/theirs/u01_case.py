# a file or a folder of the source gets the same name in other letters (film -> Film; composed -> decomposed) between two runs, with and without new content
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('u01', BASE if '--hfs' in sys.argv else SCR)
def ren(a, b): m = a + '.tmp_rename'; os.rename(a, m); os.rename(m, b)
T1, T2 = 1_700_000_000, 1_700_500_000
CASES = {
 'folder film -> Film, nothing else': lambda s: ren(s + '/film', s + '/Film'),
 'folder film -> Film, a.mov newer, same size': lambda s: (ren(s + '/film', s + '/Film'), put(s, 'Film/a.mov', b'N' * 5000, mtime=T2)),
 'folder film -> Film, a.mov newer, larger': lambda s: (ren(s + '/film', s + '/Film'), put(s, 'Film/a.mov', b'N' * 9000, mtime=T2)),
 'folder film -> Film, a.mov gone': lambda s: (ren(s + '/film', s + '/Film'), os.rename(s + '/Film/a.mov', s + '/../a.away')),
 'file a.mov -> A.MOV, nothing else': lambda s: ren(s + '/film/a.mov', s + '/film/A.MOV'),
 'file a.mov -> A.MOV, newer': lambda s: (ren(s + '/film/a.mov', s + '/film/A.MOV'), put(s, 'film/A.MOV', b'N' * 9000, mtime=T2)),
 'café -> café, newer': lambda s: (ren(s + '/café.mov', s + '/café.mov'), put(s, 'café.mov', b'N' * 9000, mtime=T2)),
 'a.mov and b.mov change names': lambda s: (os.rename(s + '/film/a.mov', s + '/film/x'), os.rename(s + '/film/b.mov', s + '/film/a.mov'), os.rename(s + '/film/x', s + '/film/b.mov')),
 'a.mov -> b.mov, b.mov gone': lambda s: (os.rename(s + '/film/b.mov', s + '/../b.away'), os.rename(s + '/film/a.mov', s + '/film/b.mov')),
 'a.mov -> b.mov, b.mov -> c.mov (numbered anew)': lambda s: (os.rename(s + '/film/b.mov', s + '/film/c.mov'), os.rename(s + '/film/a.mov', s + '/film/b.mov')),
}
for maker, mk in ((new, '1.2.2'), (old, '1.2.1')):
    for what, ch in CASES.items():
        w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'
        for n, x in (('film/a.mov', b'A'), ('film/b.mov', b'B'), ('café.mov', b'C')): put(s, n, x * 5000, mtime=T1)
        r1 = maker(s, t, l); had = contents(t); ch(s)
        r2 = new(s, t, l); tr = truth(s, t, l, r2); v = check(t, l); r3 = new(s, t, l); tr3 = truth(s, t, l, r3); now = contents(t)
        lost = [v_ for k, v_ in had.items() if k not in now]
        print('%-6s %-50s %s | verify %s | again %s' % (mk, what, brief(r2)[:140], v.rc, brief(r3)[:110]), flush=True)
        for n, x in (('COMPLAINT', tr), ('COMPLAINT again', tr3), ('replaced or lost', lost)):
            if x: print('          %s %s' % (n, str(x)[:420]))
        ps = [(a, b[:60], ascii(c)) for a, b, c in probs(l) if a != 'same_disk']
        if ps: print('          problems now', ps[:4])
        if r3.rc: print('          the check says', [(q[0], q[3]) for q in verified(l) if q[0] not in ('OK', 'GONE')][-4:], 'in the copy:', tree(t))
print(d)
