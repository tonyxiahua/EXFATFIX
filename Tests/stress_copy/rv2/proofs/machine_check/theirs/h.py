# h.py - what the minimal scripts here share (loaded with exec; python3 -I).  Uses R/exfat-doctor with its real constants and waiting times.
# Writes only below my scratch folder S/rv2_machine/min.  EXE=path in the environment takes another binary.
import os as _os_env; _EXFAT_STRESS_OLD = _os_env.environ.get("EXFAT_STRESS_OLD") or _os_env.sys.exit("set EXFAT_STRESS_OLD first, see Tests/README.md"); _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import ctypes, json, os, random, subprocess, sys, time
R = (_EXFAT_STRESS_OLD + '/review2')
S = (_EXFAT_TEST_SCRATCH + '/me_rv2/machine_check/min')
EXE = os.environ.get('EXE') or R + '/exfat-doctor'
LIB = R + '/machine/libfy.dylib'          # the fault library (fx.c) with two things more: rename_np, and a source that calls itself exFAT
_c = ctypes.CDLL(None, use_errno=True)
_c.setxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
_c.getxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]; _c.getxattr.restype = ctypes.c_ssize_t
TAGS = 'com.apple.metadata:_kMDItemUserTags'


def setx(p, n, v): assert _c.setxattr(os.fsencode(p), n.encode(), v, len(v), 0, 1) == 0, p


def getx(p, n):
    b = ctypes.create_string_buffer(4096); m = _c.getxattr(os.fsencode(p), n.encode(), b, 4096, 0, 1)
    return None if m < 0 else b.raw[:m]


def data(seed, n): return random.Random(seed).randbytes(n)


class Case:
    def __init__(self, name):
        k = 1
        while os.path.lexists('%s/%s_%02d' % (S, name, k)): k += 1
        self.b = '%s/%s_%02d' % (S, name, k); os.makedirs(self.b + '/src'); os.makedirs(self.b + '/aside'); self.n = 0
        self.src, self.dst, self.log = self.b + '/src', self.b + '/dst', self.b + '/log'
        print('== %s   (%s)\n   in %s' % (name, EXE.replace(R, 'R'), self.b))

    def put(self, rel, d, t=1_700_000_000, side='src'):
        p = '%s/%s/%s' % (self.b, side, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f: f.write(d)
        os.utime(p, (t, t)); return p

    def aside(self, p): self.n += 1; os.rename(p, '%s/aside/%d' % (self.b, self.n))

    def run(self, what, *args, fx=None, out=None, fake=None, verify=True, quiet=False):
        e = {k: v for k, v in os.environ.items() if not k.startswith('FX')}
        e['DYLD_INSERT_LIBRARIES'] = LIB; e['FX_ROOTS'] = 'src=%s;dst=%s;log=%s' % (self.src, self.dst, self.log)
        if fx: e['FX'] = fx
        if out: e['FX_OUT'] = out
        if fake: e['FX_FAKE'] = 'root=src,fstype=%s,mount=1' % fake
        self.n += 1; e['FX_LOG'] = '%s/fx%d.log' % (self.b, self.n)
        a = ['copy', self.src, self.dst, '--log', self.log, '--speed', 'full', '--progress-json'] + (['--verify'] if verify else []) if what == 'copy' else ['verify', self.dst, '--log', self.log, '--progress-json']
        t = time.time(); r = subprocess.run([EXE] + a + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e, cwd='/', timeout=600); t = time.time() - t
        ev = [json.loads(l) for l in r.stdout.decode('utf-8', 'replace').splitlines() if l.startswith('{')]
        self.ev = ev; self.rc = r.returncode
        last = lambda n: ([x for x in ev if x.get('event') == n] or [{}])[-1]
        c = {k: v for k, v in last('copied').items() if v and k in ('filesCopied', 'filesSkipped', 'filesFailed', 'filesDamaged', 'dirsFailed', 'keptAside', 'changedInCopy', 'problems', 'notes', 'xattrSet')}
        v = {k: v for k, v in last('verified').items() if v and k in ('ok', 'damaged', 'mismatch', 'sizeDiff', 'missing', 'readError', 'notCopied', 'changed', 'problems')}
        fired = [l.split('FIRED ')[-1].strip() for l in open(e['FX_LOG'], errors='replace') if 'FIRED' in l or 'PULLED' in l or 'BACK' in l] if os.path.exists(e['FX_LOG']) else []
        print('-- %s %s%s%s: code %d, %.1f s%s%s' % (what, '--verify ' if verify and what == 'copy' else '', ' '.join(args), '  [%s]' % (fx or out) if fx or out else '', r.returncode, t, '  copy %s' % c if c else '', '  check %s' % v if v else ''))
        for l in fired[:3]: print('     fault: ' + l.replace(self.b, ''))
        if len(fired) > 3: print('     ... %d faults in all' % len(fired))
        for l in r.stderr.decode('utf-8', 'replace').splitlines()[:3]: print('     stderr: ' + l[:240].replace(self.b, ''))
        if not quiet: self.problems()
        return r.returncode

    def rows(self, name):
        try: return [l.split('\t') for l in open('%s/%s' % (self.log, name), encoding='utf-8', errors='replace').read().split('\n')[1:] if l]
        except FileNotFoundError: return []

    def problems(self):
        for x in self.rows('copy.problems.tsv'): print('     copy.problems.tsv: %s' % ' | '.join(x))
        for x in self.rows('copy_verify.verified.tsv'):
            if x[0] != 'OK': print('     copy_verify.verified.tsv: %s' % ' | '.join(x[:1] + x[3:4]))

    def manifest(self):
        for x in self.rows('copy.manifest.tsv'): print('     copy.manifest.tsv: %s' % ' | '.join([x[0], x[1], x[5][:8], x[6], x[7]]))

    def tree(self):
        for d, ds, fs in sorted(os.walk(self.dst)):
            for f in sorted(fs): p = d + '/' + f; print('     in the copy: %s  (%d bytes)' % (p[len(self.dst) + 1:], os.lstat(p).st_size))
