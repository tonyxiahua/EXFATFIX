#!/usr/bin/python3 -I
"""v4_packets.py OUT OLD_UNTRUNC NEW_UNTRUNC MAX_MB CASES.json [name...]: is every picture and sound packet that lies in a cut video found again,
at the right place and with the right length?  Compares the packets of the repaired file (place in the file, size) with the
original's.  Reads the originals only; the cut copies and the results go into OUT."""
import os as _os_env; _EXFAT_WORK_VOLUME = _os_env.environ.get("EXFAT_WORK_VOLUME") or _os_env.sys.exit("set EXFAT_WORK_VOLUME first, see Tests/README.md")
import sys, os, json, subprocess, re, difflib
from concurrent.futures import ThreadPoolExecutor
OUT, OLD, NEW, MB, CASES = sys.argv[1:6]; names = sys.argv[6:]; FF = '/opt/homebrew/bin/ffprobe'; ROOT = (_EXFAT_WORK_VOLUME + '/')
os.makedirs(OUT, exist_ok=True)
def packets(path, part=None):
    iv = []
    if part and part < .7:
        d = subprocess.run([FF, '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path], capture_output=True, text=True).stdout.strip()
        iv = ['-read_intervals', '%%+%.1f' % (float(d) * part * 1.5 + 5)]     # (no need to read all of a long one)
    r = subprocess.run([FF, '-v', 'error'] + iv + ['-show_entries', 'packet=stream_index,pos,size', '-of', 'csv=p=0', path], capture_output=True, text=True)
    out = {}
    for l in r.stdout.split('\n'):
        c = l.strip().strip(',').split(',')
        if len(c) >= 3 and c[2].lstrip('-').isdigit() and c[1].isdigit(): out.setdefault(int(c[0]), []).append((int(c[2]), int(c[1])))
    return out
def streams(path):
    r = subprocess.run([FF, '-v', 'error', '-show_entries', 'stream=index,codec_type,codec_name,profile,has_b_frames', '-of', 'json', path], capture_output=True, text=True)
    return {s['index']: (s['codec_type'], s.get('codec_name'), s.get('profile'), s.get('has_b_frames')) for s in json.loads(r.stdout)['streams']}
def mdat(path):
    pos, size = 0, os.path.getsize(path)
    with open(path, 'rb') as f:
        while pos + 8 <= size:
            f.seek(pos); h = f.read(16); n = int.from_bytes(h[:4], 'big'); hd = 8
            if n == 1: n, hd = int.from_bytes(h[8:16], 'big'), 16
            if h[4:8] == b'mdat': return pos + hd
            if n < 8: break
            pos += n
def one(case):
    name, b, a = case; text = []; print = lambda *x, **k: text.append(' '.join(str(y) for y in x))
    if names and name not in names: return text
    B, A = (x if x.startswith('/') else ROOT + x for x in (b, a))
    if not os.path.exists(B) or not os.path.exists(A): print(name, 'not there'); return text
    size = os.path.getsize(B); cut = min(size * 6 // 10, int(MB) << 20) // 262144 * 262144; c = OUT + '/%s_cut%s' % (name, os.path.splitext(B)[1])
    with open(B, 'rb') as f, open(c, 'wb') as o:
        left = cut
        while left: d = f.read(min(8 << 20, left)); o.write(d); left -= len(d)
    st = streams(B); orig = packets(B, cut / size); base = mdat(B); inside = {i: [p for p in v if p[0] + p[1] <= cut] for i, v in orig.items()}
    print('== %s  %s  %.0f MB of %.0f MB' % (name, os.path.basename(B)[:40] if name in ('self',) else '', cut / 1e6, size / 1e6), '; '.join('%d %s' % (i, ' '.join(str(x) for x in s)) for i, s in st.items() if s[0] in ('video', 'audio')))
    for tag, exe in (('old', OLD), ('new', NEW)):
        o = OUT + '/%s_%s%s' % (name, tag, os.path.splitext(B)[1])
        r = subprocess.run([exe, '-n', '-dst', o, A, c], capture_output=True); said = (r.stdout + r.stderr).decode(errors='replace')
        up = re.findall(r'premature end \(~([0-9.e+-]+)%', said)
        if not os.path.exists(o) or not os.path.getsize(o): print('   %s rc %d: nothing written; %s' % (tag, r.returncode, said[-200:].strip().replace('\n', ' | '))); continue
        rs, rp, rb = streams(o), packets(o), mdat(o); line = []
        for i, s in st.items():
            if s[0] not in ('video', 'audio'): continue
            js = [j for j, t in rs.items() if t[0] == s[0] and t[1] == s[1]]
            got = set((p - rb + base, n) for j in js for p, n in rp.get(j, [])); want = set(inside.get(i, []))
            if s[0] == 'audio' and s[1].startswith('pcm'):
                cov = lambda q: sum(n for _, n in q); line.append('%s bytes %d of %d' % (s[0], cov(got), cov(want))); continue
            # (the pieces lie behind each other as before, but not always at the same distance: compared by their lengths, in order)
            x, y = [n for _, n in sorted(want)], [n for _, n in sorted(got)]
            same = sum(m.size for m in difflib.SequenceMatcher(None, x, y, autojunk=False).get_matching_blocks()) if max(len(x), len(y)) < 6000 else len(got & want)
            line.append('%s %d of %d right, %d wrong' % (s[0], same, len(x), len(y) - same))
        print('   %s rc %d gave up at %s%%: %s' % (tag, r.returncode, up[-1] if up else '-', '; '.join(line)), flush=True)
    return text
with ThreadPoolExecutor(int(os.environ.get('JOBS', '4'))) as ex:
    for text in ex.map(one, json.load(open(CASES))):
        if text: print('\n'.join(text), flush=True)
