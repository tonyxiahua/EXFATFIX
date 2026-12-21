# my own helpers (second opinion); loaded with exec
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md"); _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import hashlib, json, os, random, shutil, signal, struct, subprocess, sys, time, threading
C = (_EXFAT_STRESS_HOME + '/rv')
S = (_EXFAT_TEST_SCRATCH + '/me_rv')
EXE = os.environ.get('EXE', (_EXFAT_STRESS_OLD + '/snap2/exfat-doctor'))
LIB = C + '/lib/libinj.dylib'

def place(name, apfs=False):
    p = '%s/%s/%s_%s_%d' % (S if apfs else C, 't', name, time.strftime('%H%M%S'), os.getpid()); n = 0
    while os.path.exists(p): n += 1; p += 'x'
    os.makedirs(p); return p

def wr(p, data, t=1700000000.0):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f: f.write(data)
    if t: os.utime(p, (t, t))
    return data

def h(x): return hashlib.sha256(x if isinstance(x, (bytes, bytearray)) else rd(x)).hexdigest()
def rd(p):
    with open(p, 'rb') as f: return f.read()

class R: pass
def go(args, inj=None, lib=None, env=None, timeout=900, exe=None):
    e = dict(os.environ); libs = ([LIB] if inj or (env and ('CLOCKX' in env or 'MEMOUT' in env)) else []) + ([lib] if lib else [])
    if libs: e['DYLD_INSERT_LIBRARIES'] = ':'.join(libs)
    if inj: e['INJ'] = ';'.join(inj) if isinstance(inj, (list, tuple)) else inj
    if env: e.update(env)
    t = time.time(); p = subprocess.run([exe or EXE] + args, capture_output=True, env=e, timeout=timeout); r = R()
    r.rc, r.out, r.err, r.secs = p.returncode, p.stdout.decode('utf-8', 'replace'), p.stderr.decode('utf-8', 'replace'), time.time() - t
    r.ev = [json.loads(l) for l in r.out.splitlines() if l.startswith('{')]
    r.copied = next((x for x in r.ev if x.get('event') == 'copied'), None); r.verified = next((x for x in r.ev if x.get('event') == 'verified'), None)
    return r

def start(args, inj=None, env=None, exe=None, out=subprocess.PIPE):
    e = dict(os.environ)
    if inj: e['DYLD_INSERT_LIBRARIES'] = LIB; e['INJ'] = ';'.join(inj) if isinstance(inj, (list, tuple)) else inj
    if env: e.update(env)
    return subprocess.Popen([exe or EXE] + args, env=e, stdout=out, stderr=subprocess.STDOUT)

def copy(src, dst, log, inj=None, verify=True, extra=(), **kw):
    return go(['copy', src, dst, '--log', log, '--speed', 'full', '--progress-json'] + (['--verify'] if verify else []) + list(extra), inj, **kw)
def verify(dst, log, fresh=False, **kw): return go(['verify', dst, '--log', log] + (['--fresh'] if fresh else []), **kw)

def lines(p):
    try: return rd(p).decode('utf-8', 'replace').split('\n')
    except OSError: return []
def problems(log, tag='copy'): return lines('%s/%s.problems.tsv' % (log, tag))[1:-1]
def errors(log, tag='copy'): return lines('%s/%s.errors.tsv' % (log, tag))[1:-1]
def manifest(log, tag='copy'): return lines('%s/%s.manifest.tsv' % (log, tag))[1:-1]
def logtext(log, tag='copy'): return lines('%s/%s.log' % (log, tag))[:-1]
def result(log, tag='copy'):
    try: return json.loads(rd('%s/%s.result.json' % (log, tag)))
    except (OSError, ValueError): return None
def tree(d): return sorted('%s(%d)' % (os.path.relpath(os.path.join(a, f), d), os.lstat(os.path.join(a, f)).st_size) for a, _, fs in os.walk(d) for f in fs)
def brief(r):
    c, v = r.copied or {}, r.verified or {}
    a = {k: c.get(k) for k in ('filesCopied', 'filesSkipped', 'filesFailed', 'filesDamaged', 'dirsFailed', 'keptAside', 'changedInCopy', 'notShown', 'outages', 'problems', 'notes', 'code') if c.get(k) not in (None, 0) or k == 'code'}
    b = {k: v.get(k) for k in ('ok', 'damaged', 'mismatch', 'sizeDiff', 'missing', 'readError', 'notCopied', 'problems', 'code') if v.get(k) not in (None, 0) or k == 'code'}
    return 'rc=%s copy=%s verify=%s %.1fs%s' % (r.rc, a, b, r.secs, (' STDERR ' + r.err.strip()[:300]) if r.err.strip() else '')
def say(*a): print(*a, flush=True)
