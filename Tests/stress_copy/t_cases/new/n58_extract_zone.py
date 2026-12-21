#!/usr/bin/python3 -I
# n58_extract_zone.py ZONELESS.IMG NEWDIR EXE... : the copy was made in Shanghai, the read-out is made in Los Angeles; the disk's dates say no time zone
import os, sys, json, hashlib, subprocess
img, new = sys.argv[1:3]; os.makedirs(new); H = 'status size mtime birthtime src_ino sha256 relpath dst_relpath dst_mtime bad_bytes lacking mtime_ns fork stamp marks made'.split()
def run(exe, zone, out, log, *a):
    os.makedirs(log, exist_ok=True); r = subprocess.run([exe, 'extract', img, out, '--log', log] + list(a), env=dict(os.environ, TZ=zone), stdout=subprocess.PIPE, stderr=subprocess.STDOUT); return r.returncode, r.stdout.decode(errors='replace')
def tree(d): return sorted(os.path.relpath(os.path.join(r, f), d) for r, _, x in os.walk(d) for f in x)
def copylist(d, log, change=None):
    os.makedirs(log); L = ['\t'.join(H)]
    for n, f in enumerate(tree(d)):
        s = os.lstat(d + '/' + f); t = int(s.st_mtime) + (change(n, f) if change else 0)
        L.append('\t'.join(map(str, ['OK', s.st_size, t, int(s.st_birthtime), 100 + n, hashlib.sha256(open(d + '/' + f, 'rb').read()).hexdigest(), f, f, '%d.000' % t, 0, '-', 0, '-', -1, '-', '-'])))
    open(log + '/copy.manifest.tsv', 'w').write('\n'.join(L) + '\n'); json.dump(dict(finished=True, code=0, problems=0, when='x', lines=len(L)), open(log + '/copy.result.json', 'w'))
for k, exe in enumerate(sys.argv[3:]):
    W = '%s/%d' % (new, k); all = W + '/all'; print('==', os.path.basename(exe)); rc, o = run(exe, 'Asia/Shanghai', all, W + '/l0', '--path', '/'); have = tree(all); print('the disk has', len(have), 'files (rc %d)' % rc)
    copylist(all, W + '/copy1')
    for zone in ['Asia/Shanghai', 'America/Los_Angeles']:
        out = W + '/' + zone.split('/')[1]; rc, o = run(exe, zone, out, out + '_log', '--copied', W + '/copy1/copy.manifest.tsv'); print('  read out in %-20s rc %d: %d files' % (zone, rc, len(tree(out)) if os.path.isdir(out) else 0), tree(out)[:4] if os.path.isdir(out) else '')
    # two files were worked on since: another date by 10 s, another by one hour more than all the others
    copylist(all, W + '/copy2', lambda n, f: -10 if n == 1 else -3600 if n == 2 else 0)
    out = W + '/worked'; rc, o = run(exe, 'America/Los_Angeles', out, out + '_log', '--copied', W + '/copy2/copy.manifest.tsv'); t = tree(out) if os.path.isdir(out) else []; print('  two were changed since (%s):' % ', '.join(have[1:3]), 'rc %d: %d files' % (rc, len(t)), t[:5])
    # the whole disk was read out in Shanghai; the same once more in Los Angeles, into the same folder
    l0 = W + '/l0'
    for zone in ['Asia/Shanghai', 'America/Los_Angeles', 'America/Los_Angeles']:
        rc, o = run(exe, zone, all, l0, '--path', '/'); t = tree(all); d = [json.loads(x[x.index('{'):]) for x in o.splitlines() if '{"' in x and x.rstrip().endswith('}')]
        n = {k: v for x in d for k, v in x.items() if k in ('files', 'alreadyThere', 'damaged') and x.get('event') != 'progress'}
        p = [x.split('\t')[0] for x in open(l0 + '/' + [f for f in os.listdir(l0) if f.endswith('.problems.tsv')][0])] if [f for f in os.listdir(l0) if f.endswith('.problems.tsv')] else []
        print('  once more in %-20s rc %d: %d files there now,' % (zone, rc, len(t)), n, {k: p.count(k) for k in sorted(set(p))}, 'rows in the list:', sum(1 for f in os.listdir(l0) if f.endswith('.manifest.tsv') for _ in open(l0 + '/' + f)) - 1)
