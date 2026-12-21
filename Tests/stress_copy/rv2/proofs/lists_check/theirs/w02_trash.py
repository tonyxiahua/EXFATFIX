# the source's trash cannot be opened (the normal state for a program without full disk access); a copy begun with an older version, then 1.2.2 goes on
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('w02', BASE)
NT = ['--no-trash']
MK = {'1.2.1': lambda s, t, l, m: old(s, t, l, more=m), 'py1': lambda s, t, l, m: py(PY1, s, t, l, ['--tag', 'copy']), 'py2': lambda s, t, l, m: py(PY2, s, t, l, ['--tag', 'copy']), '1.2.2': lambda s, t, l, m: new(s, t, l, more=m)}
def line(l): return [x.split('\t')[0] + ' ' + x.split('\t')[-1][:40] for x in open(l + '/copy.manifest.tsv', encoding='utf-8', errors='replace').read().split('\n') if 'Trash' in x or '废纸' in x]
for nm, mk in MK.items():
    for what in ('.Trashes closed', '.Trashes/501 closed', 'a file in the trash closed'):
        for first, then in (([], []), ([], NT)):
            w = newdir('w', d); s, t, l = w + '/src', w + '/dst', w + '/log'; small_tree(s, n=3); put(s, '.Trashes/501/old.mov', b'old' * 300); put(s, '.Trashes/501/more/older.mov', b'older' * 300)
            p = s + {'.Trashes closed': '/.Trashes', '.Trashes/501 closed': '/.Trashes/501', 'a file in the trash closed': '/.Trashes/501/old.mov'}[what]; os.chmod(p, 0)
            r1 = mk(s, t, l, first); ln = line(l); r2 = new(s, t, l, more=then); v = check(t, l); r3 = new(s, t, l, more=then)
            ps = [(a, b[:50], c[:40]) for a, b, c in probs(l) if a != 'same_disk']
            w2 = newdir('w', d); rn = new(s, w2 + '/dst', w2 + '/log', more=then)
            print('%-6s %-27s then %-10s: run 1 rc %s %s | 1.2.2 rc %s, verify alone %s, again %s | into a new place rc %s%s' % (nm, what, ' '.join(then) or '(the same)', r1.rc, ln, r2.rc, v.rc, r3.rc, rn.rc, '   <<<<' if r3.rc != rn.rc else ''), flush=True)
            if ps: print('        problems', ps[:5])
            os.chmod(p, 0o700)
print(d)
