#!/usr/bin/python3 -I
"""check_quotes.py DOC.md SOURCEDIR... : which words in “quotes” or 「brackets」 of a document are not in the sources as they stand (a number or N in the
document matches an interpolation).  For finding texts of the app that the document quotes and that have changed since."""
import os, re, sys
doc = open(sys.argv[1], encoding='utf-8').read()
src = ''
for d in sys.argv[2:]:
    for r, _, fs in os.walk(d):
        for f in fs:
            if f.endswith(('.swift', '.py', '.sh', '.md')): src += open(os.path.join(r, f), encoding='utf-8', errors='replace').read() + '\n'
flat = re.sub(r'\\\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)', '\x01', src)        # \( ... ) -> one sign
strings = set(re.findall(r'"((?:[^"\\\n]|\\.)*)"', flat))
parts = [s for s in strings if '\x01' in s]
pats = []
for s in parts:
    p = re.escape(s).replace(re.escape('\x01'), '.{0,60}?')
    if len(s.replace('\x01', '')) >= 2: pats.append(re.compile(p))
missing = []
for m in re.finditer(r'“([^”\n]{2,120})”|「([^」\n]{2,120})」', doc):
    q = (m.group(1) or m.group(2)).strip(); line = doc.count('\n', 0, m.start()) + 1
    if q in flat: continue
    if any(p.fullmatch(q) or p.search(q) and len(p.pattern) > 12 for p in pats): continue
    q2 = re.sub(r'\bN\b|\d[\d.,]*', '\x01', q)
    if q2 != q and any(re.sub(r'\s', '', q2) in re.sub(r'\s', '', s) for s in parts): continue
    missing.append((line, q))
for l, q in missing: print('%4d  %s' % (l, q))
print(len(missing), 'not found')
