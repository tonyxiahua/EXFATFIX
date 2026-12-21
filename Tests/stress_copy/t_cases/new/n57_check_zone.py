#!/usr/bin/python3 -I
# n57_check_zone.py IMAGE NEWDIR EXE... : an exFAT image whose dates say no time zone, checked in three time zones: the key of its content must not change
import os, sys, json, shutil, subprocess
img, new = sys.argv[1:3]; os.makedirs(new); b = bytearray(open(img, 'rb').read()); n = 0
def total(e):
    s = 0
    for i, x in enumerate(e):
        if i not in (2, 3): s = ((s << 15 | s >> 1) & 0xFFFF) + x & 0xFFFF
    return s
for o in range(0, len(b) - 64, 32):
    if b[o] == 0x85 and 2 <= b[o + 1] <= 18 and b[o + 32] == 0xC0:
        e = b[o: o + 32 * (b[o + 1] + 1)]
        if total(e) == e[2] | e[3] << 8:
            e[22] = e[23] = e[24] = 0; t = total(e); e[2], e[3] = t & 255, t >> 8; b[o: o + len(e)] = e; n += 1
p = new + '/zoneless.img'; open(p, 'wb').write(b); print(n, 'entries without a time zone now')
bad = 0
for exe in sys.argv[3:]:
    got = {}
    for z in ['Asia/Tokyo', 'Asia/Shanghai', 'America/New_York']:
        j = new + '/r.json'; subprocess.run([exe, 'check', p, '--json', j], env=dict(os.environ, TZ=z), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); r = json.load(open(j)); got[z] = r['contentKey']
    same = len(set(got.values())) == 1; print(os.path.basename(exe), 'the same key everywhere' if same else 'ANOTHER KEY IN ANOTHER ZONE', got)
# something else is found as another content: one date, one second later
e0 = next(o for o in range(0, len(b) - 64, 32) if b[o] == 0x85 and b[o + 32] == 0xC0 and not b[o + 4] & 0x10 and total(b[o: o + 32 * (b[o + 1] + 1)]) == b[o + 2] | b[o + 3] << 8)
e = b[e0: e0 + 32 * (b[e0 + 1] + 1)]; e[12] ^= 1; t = total(e); e[2], e[3] = t & 255, t >> 8; b[e0: e0 + len(e)] = e; open(new + '/later.img', 'wb').write(b)
for exe in sys.argv[3:]:
    k = []
    for q in [p, new + '/later.img']: subprocess.run([exe, 'check', q, '--json', new + '/r.json'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); k.append(json.load(open(new + '/r.json'))['contentKey'])
    print(os.path.basename(exe), 'a file with another date gives another key:', k[0] != k[1])
