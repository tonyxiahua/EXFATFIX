# C1 in other circumstances: (a) the source can be read again when the copy is read back, (b) the app's layout: copy and lists on one disk, pulled out,
# (c) the same layout, one error only, (d) no check after the first copy, (e) a copy that was all right (OK), its date touched by the person, with a bad spot
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/mine/k.py')).read())
BAD = 'op=pread,root=src,ends=/src/DCIM/clip.mov,from=100000,to=104096,err=5'
ONE = 'op=pread,root=dst,ends=/copy/DCIM/clip.mov,skip=0,count=1,err=%d'

class App(Case):                       # everything that is written lies on the one disk "out"
    def __init__(self, name):
        Case.__init__(self, name); os.makedirs(self.b + '/out'); self.dst, self.log = self.b + '/out/copy', self.b + '/out/copy_lists'
    def run(self, what, *args, fx=None, out=None, verify=True, quiet=False):
        e = {k: v for k, v in os.environ.items() if not k.startswith('FX')}
        e['DYLD_INSERT_LIBRARIES'] = LIB; e['FX_ROOTS'] = 'src=%s;dst=%s' % (self.src, self.b + '/out')
        if fx: e['FX'] = fx
        if out: e['FX_OUT'] = out
        self.n += 1; e['FX_LOG'] = '%s/fx%d.log' % (self.b, self.n)
        a = ['copy', self.src, self.dst, '--log', self.log, '--speed', 'full', '--progress-json'] + (['--verify'] if verify else []) if what == 'copy' else ['verify', self.dst, '--log', self.log, '--progress-json']
        t = time.time(); r = subprocess.run([EXE] + a + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e, cwd='/', timeout=600); t = time.time() - t
        fired = [l.split('FIRED ')[-1].strip() for l in open(e['FX_LOG'], errors='replace') if ('FIRED' in l or 'PULLED' in l) and '/out' in l]
        print('-- %s %s %s: code %d, %.1f s  %s' % (what, ' '.join(args), '[%s]' % (fx or out) if fx or out else '', r.returncode, t, '; '.join(fired[:2]).replace(self.b, '')))
        for l in r.stderr.decode('utf-8', 'replace').splitlines()[:2]: print('     stderr: ' + l[:300].replace(self.b, ''))
        if not quiet: self.problems()
        return r.returncode

def end(c):
    print('   the copy is the same as the source: %s; last line of the list: %s' % (rd(c.src + '/DCIM/clip.mov') == rd(c.dst + '/DCIM/clip.mov'), [x[0] for x in c.rows('copy.manifest.tsv') if x[6] == 'DCIM/clip.mov']))

which = sys.argv[1:] or 'abcde'
if 'a' in which:
    c = App('c1a_source_is_fine_again'); c.put('DCIM/clip.mov', data(1, 3_000_000)); c.run('copy', fx=BAD, quiet=True)
    print('   the person cleans the plug: the source can be read completely now; one error while the copy is read back'); c.run('copy', fx=ONE % 5)
    print('   everything is healthy from now on'); c.run('copy'); c.run('verify', '--fresh', quiet=True); end(c)
if 'b' in which:
    for cached, statok, stale in ((0, 0, 0), (1, 1, 1.5), (0, 0, 0.3)):
        c = App('c1b_pulled_out'); c.put('DCIM/clip.mov', data(1, 3_000_000)); c.put('DCIM/b.mov', data(2, 5000)); c.run('copy', fx=BAD, quiet=True)
        c.run('copy', out='root=dst,op=pread,path=/copy/DCIM/clip.mov,stale=%s,gone=4,cached=%d,statok=%d' % (stale, cached, statok))
        c.run('copy', fx=BAD, quiet=True); end(c)
if 'c' in which:
    for e in (5, 60):
        c = App('c1c_one_error'); c.put('DCIM/clip.mov', data(1, 3_000_000)); c.put('DCIM/b.mov', data(2, 5000)); c.run('copy', fx=BAD, quiet=True)
        c.run('copy', fx=BAD + ';' + ONE % e); c.run('copy', fx=BAD, quiet=True); end(c)
if 'd' in which:
    c = App('c1d_without_check'); c.put('DCIM/clip.mov', data(1, 3_000_000)); c.run('copy', fx=BAD, quiet=True, verify=False)
    c.run('copy', fx=BAD + ';' + ONE % 5, verify=False); c.run('copy', fx=BAD, verify=False, quiet=True); c.run('verify', quiet=True); end(c); c.tree()
if 'e' in which:
    c = App('c1e_whole_copy_touched'); c.put('DCIM/clip.mov', data(1, 3_000_000)); c.run('copy', quiet=True)
    print('   a program of the person touches the date of the copy (the content stays); later the copy has a bad spot, for ever'); os.utime(c.dst + '/DCIM/clip.mov', (1_750_000_000,) * 2)
    LAST = 'op=pread,root=dst,ends=/copy/DCIM/clip.mov,from=2000000,to=2004096,count=-1,err=5'
    c.run('copy', fx=LAST); c.run('verify', '--fresh', fx=LAST); c.run('copy', fx=LAST); end(c)
