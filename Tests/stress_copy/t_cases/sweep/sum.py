# compact summary of the sweeps: sum.py FILE.jsonl ... ; groups by what went wrong and by the call that failed
import os as _os_env; _EXFAT_WORK_VOLUME = _os_env.environ.get("EXFAT_WORK_VOLUME") or _os_env.sys.exit("set EXFAT_WORK_VOLUME first, see Tests/README.md")
import json, re, sys
tot = {}
def short(f): 
    f = re.sub(r'^[\d.]+ ', '', f); f = f.replace('PULLED src at call', 'PULLED at call'); f = re.sub(r'FIRED rule (\d+) at call (\d+): ', r'', f); f = re.sub((_EXFAT_WORK_VOLUME + r'/\S*?/cases/sweep/(src_\w+|\S+?/\d{5})'), lambda m: 'S' if m.group(1).startswith('src_') else 'W', f); f = re.sub(r'/private/tmp/\S*?/cases/\S+?/\d{5}', 'W', f)
    return re.sub(r' off=\d+ n=\d+', '', f)
for fn in [a for a in sys.argv[1:] if a != '-v']:
    for l in open(fn):
        r = json.loads(l); tot.setdefault('runs', 0); tot['runs'] += 1
        for b in r['bad']:
            b = re.sub(r"'(filesTotal|ok)': \d+(, )?", '', b); b = re.sub(r"[^'：，]*（(E[A-Z]+|errno\d+)）", '<E>', b); b = re.sub(r"'<E>'", '<E>', b)
            if b.startswith('FALSE_ALARM') and '-v' not in sys.argv: b = 'FALSE_ALARM ' + ' '.join(sorted(set(re.findall(r"\['([A-Z_]+)'", b))))
            tot.setdefault('B', {}).setdefault(b, []).append((fn.split('/')[-1].replace('.jsonl', ''), r, short(r['fired'][0]) if r['fired'] else '-'))
print('runs', tot.get('runs'))
for b, rs in sorted(tot.get('B', {}).items(), key=lambda x: (x[0].startswith('('), -len(x[1]))):
    calls = {}
    for fn, r, f in rs:
        m = re.match(r'(\w+) (.*?)( err=(\d+))?$', f); k = (m.group(1) + ' ' + m.group(2)[:70]) if m else f[:90]; calls.setdefault(k, set()).add((m.group(4) if m else '') or '')
    print('%5d x %s' % (len(rs), b[:300]))
    for k, es in list(calls.items())[:6]: print('            %s   err %s' % (k, ','.join(sorted(es))))
    if len(calls) > 6: print('            ... %d different calls' % len(calls))
    print('            e.g. %s #%d rc=%s rc2=%s %s %s' % (rs[0][0], rs[0][1]['n'], rs[0][1]['rc'], rs[0][1]['rc2'], rs[0][1]['fx'] or rs[0][1]['out'], rs[0][1]['fatal']))
