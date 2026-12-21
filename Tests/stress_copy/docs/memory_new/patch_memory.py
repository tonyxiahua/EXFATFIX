#!/usr/bin/python3 -I
"""patch_memory.py MEMDIR : the memory files after the copier was fixed (1.2.2 packed, not installed yet)"""
import sys, os
d = sys.argv[1]
def edit(name, pairs):
    p = os.path.join(d, name); t = open(p, encoding='utf-8').read()
    for a, b in pairs:
        assert t.count(a) == 1, (name, t.count(a), a[:80]); t = t.replace(a, b)
    open(p, 'w', encoding='utf-8').write(t); print('changed', name)

app = os.path.join(d, 'exfatdoctor-app.md'); t = open(app, encoding='utf-8').read()
a = t.index('- **Serious copier bug, confirmed 2026-12-11, NOT fixed yet**'); old = t[a:]
new = '''- **Version 1.2.2 (2026-12-12, the user said "修好它"): the copier bug of 2026-12-11 is fixed.** Packed in dist/ (app, zip, dmg; 1.2.1 in dist/older). Installing it in /Applications needs the user's OK; until then the installed app is 1.2.1, which must not be used for copying.
  - The bug: the source disk vanished inside a file of 32 MiB or more, a hole of zeros stayed in the half file, and the resume hashed it from the destination and said OK. Copying, checking, reading out, the disk pages, untrunc's error handling and the Python tools (`tools/rescue_copy.py`, `verify_copy.py`, `raw_extract.py`) were all reworked; rules and reasons are in docs/DESIGN_copy_verify.md and docs/DESIGN_app_steps.md. Read those before touching the code.
  - A copy made with 1.2.1 or older: copy again into the same folder with 1.2.2. It finds the files that were resumed (copy.log) and copies them again.
  - Tests and tools of the fix are in logs/copier_fix_1211/fix2/mine (M): `M/machine` (random machine with an independent judge), `M/sweeps.sh` (an error at every call), `M/t_cases/new` (scripted cases), `M/rv2/proofs`, `M/outage/real_sw.py` (an image is really pulled out), `M/outage/rehearse.py` (real folders of the LaCie backup against its checksums). The final build passed all of them: self-test 275, about 12,000 places of failure, about 70,000 random runs, an image pulled out four times per format, real folders.
  - Known limits, all accepted: a copy whose date a person changed and that is damaged afterwards counts as "changed by you"; on exFAT a file replaced by one of the same size and both dates is not noticed; without its list a copy is copied completely anew. The Python copier also does not bring along attributes that were given later. `exfat-doctor copy` is the better tested one: use it.
  - **Never done: clicking through the real app with a real bad disk and the password dialog; `check --flush` and the copy's "read it back from the disk" on a real exFAT destination.** Say so when it matters.
'''
t = t[:a] + new
for x, y in (
    ('''; v1.2 adds file check, self-test and the 112-script expert toolbox''', '''; v1.2 adds file check, self-test and the 112-script expert toolbox; v1.2.2 (2026-12-12) fixes the copier, packed but installed only with the user's OK'''),
    ('''(that copy is still the 1.0 text, without section 4.7)''', '''(both renewed on 2026-12-12 with the 1.2.2 text)'''),
): 
    assert t.count(x) == 1, (t.count(x), x); t = t.replace(x, y)
open(app, 'w', encoding='utf-8').write(t); print('changed exfatdoctor-app.md;', len(old), '->', len(new))

edit('lacie-18tb-check.md', [
 ('''First fix the copier bug described in [[exfatdoctor-app]] (a source outage or a stop after bad blocks gives a file with a hole that is reported OK). `rescue_copy.py` also loses links, locks, hidden marks, run permissions and creation dates later than the modification date: fix these or run a finishing pass.''',
  '''Use the fixed copier (see [[exfatdoctor-app]]), which carries over links, locks, hidden marks, run permissions and all dates: `exfat-doctor copy /Volumes/Expansion/LaCie_18TB /Volumes/LaCie_18TB --log /Volumes/Rescue/_rescue_work/logs/lacie_back --verify --speed full` (the program is inside the 1.2.2 app, Contents/MacOS). First check that LaCie is HFS+ and has the old name. Afterwards compare the new list's SHA-256 with `logs/lacie_copy/lacie_copy.manifest.tsv` (`logs/copier_fix_1211/fix2/mine/outage/rehearse.py` shows how). Rehearsed on 2026-12-12 with real folders of the backup (links, locks and hidden marks among them) and into the root of a new HFS+ disk: everything equal.'''),
])
p = os.path.join(d, 'MEMORY.md'); t = open(p, encoding='utf-8').read()
x = '''**serious copier bug confirmed 2026-12-11, not fixed yet** (source disk vanishes mid-file → hole reported OK; our own copies unaffected)'''
assert t.count(x) == 1, t.count(x)
t = t.replace(x, '''**1.2.2 (2026-12-12) fixes the copier bug (source disk vanishes mid-file → hole reported OK); packed in dist, /Applications still has 1.2.1 until the user says yes**''')
open(p, 'w', encoding='utf-8').write(t); print('changed MEMORY.md')
