# k.py - my own helpers on top of the reviewer's h.py (python3 -I, loaded with exec).  Writes only below my scratch folder, or below R/machine_check/big
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
import os
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
if os.environ.get('MC_BASE'): S = os.environ['MC_BASE']; os.makedirs(S, exist_ok=True)
import hashlib, signal, stat


def rd(p):
    with open(p, 'rb') as f: return f.read()


def have(root, d):
    """where in `root` a file with this content lies"""
    out = []
    for r, ds, fs in os.walk(root):
        for n in fs:
            p = os.path.join(r, n)
            if os.lstat(p).st_size == len(d) and rd(p) == d: out.append(os.path.relpath(p, root))
    return out


def list_lines(c):
    for x in c.rows('copy.manifest.tsv'): print('     list: ' + ' | '.join([x[0], x[1], x[4] if len(x) > 4 else '', x[5][:8], x[6], x[7]] + x[8:]))
