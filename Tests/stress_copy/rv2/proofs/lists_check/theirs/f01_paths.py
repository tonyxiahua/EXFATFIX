# source, destination and log spelled in every way; then the same copy again with another spelling: must be recognised as the same
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
base = BASE if '--hfs' in sys.argv else SCR
d = newdir('f01', base)
src = d + '/Quelle'
small_tree(src, n=6)
os.makedirs(d + '/Café/Innen'); small_tree(d + '/Café/Innen', n=3)
def go(args, cwd='/', exe=None):
    t0 = time.time()
    p = subprocess.Popen([exe or EXE] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=PLAIN, cwd=cwd)
    return finish(p, t0)
def args(s, t, l, more=()): return ['copy', s, t, '--log', l, '--speed', 'full', '--verify', '--progress-json'] + list(more)
n = 0
def case(what, s, t, l, cwd='/', src_=None, dst_=None, log_=None, first=None):
    """first: spelling of the 1st run (default the plain one), then the spelled one; must be taken for the same"""
    src_, dst_, log_ = src_ or src, dst_, log_
    r1 = go(args(*first)) if first else None
    r = go(args(s, t, l), cwd)
    print('%-46s %s %s' % (what, ('1st ' + brief(r1) + ' | ') if r1 else '', brief(r)))
    if dst_: 
        tr = truth(src_, dst_, log_, r); ex = extra(src_, dst_)
        if tr: print('      COMPLAINT', str(tr)[:400])
        if ex: print('      EXTRA', [ascii(x) for x in ex[:5]])
        ps = [q for q in probs(log_) if q[0] != 'same_disk']
        if ps: print('      problems', ps[:4])
D, L = d + '/Ziel', d + '/Liste'
plain = (src, D, L)
case('plain', *plain, dst_=D, log_=L)
case('trailing slashes', src + '/', D + '/', L + '/', dst_=D, log_=L)
case('double slashes', src.replace('/Quelle', '//Quelle//'), D.replace('/Ziel', '//Ziel'), L.replace('/Liste', '///Liste//'), dst_=D, log_=L)
case('dots', d + '/./Quelle/.', d + '/Quelle/../Ziel', d + '/Ziel/../Liste', dst_=D, log_=L)
case('relative', 'Quelle', 'Ziel', 'Liste', cwd=d, dst_=D, log_=L)
case('relative ./', './Quelle/', './Ziel/', './Liste/', cwd=d, dst_=D, log_=L)
case('relative ../', '../Quelle', '../Ziel', '../Liste', cwd=d + '/Quelle', dst_=D, log_=L)
case('relative: in the source, "."', '.', '../Ziel', '../Liste', cwd=src, dst_=D, log_=L)
case('other case of letters', d + '/qUELLE', d + '/zIEL', d + '/lISTE', dst_=D, log_=L)
for n_, t_ in (('lq', src), ('lz', D), ('ll', L)): os.symlink(t_, d + '/' + n_)
case('through links', d + '/lq', d + '/lz', d + '/ll', dst_=D, log_=L)
case('through links with a slash', d + '/lq/', d + '/lz/', d + '/ll/', dst_=D, log_=L)
os.symlink(d, d + '/up')
case('through a link above', d + '/up/Quelle', d + '/up/Ziel', d + '/up/Liste', dst_=D, log_=L)
# a first copy with each of these spellings, places not there yet
for k, (s, f) in enumerate({'slashes': lambda x: x + '/', 'double': lambda x: x.replace('/', '//'), 'up': lambda x: x.replace(d, d + '/up'), 'case': lambda x: x.replace('/N', '/n'), 'dots': lambda x: x.replace('/N', '/Quelle/../N')}.items()):
    a, b = d + '/Neu%d' % k, d + '/NListe%d' % k
    case('first copy: ' + s, src, f(a), f(b), dst_=a, log_=b)
    case('   then plain', src, a, b, dst_=a, log_=b)
case('parents missing', src, d + '/P1/P2/Ziel', d + '/P1/P3/Liste', dst_=d + '/P1/P2/Ziel', log_=d + '/P1/P3/Liste')
case('a missing folder and ".." behind it', src, d + '/Nix/../Ziel9', d + '/Nix2/../Liste9', dst_=d + '/Ziel9', log_=d + '/Liste9')
case('   then plain', src, d + '/Ziel9', d + '/Liste9', dst_=d + '/Ziel9', log_=d + '/Liste9')
print('folders now:', sorted(os.listdir(d)))
# composed / decomposed letters
c1, c2 = d + '/Café/Innen', d + '/Café/Innen'
z1, z2, l1, l2 = d + '/Zé', d + '/Zé', d + '/Lé', d + '/Lé'
case('composed', c1, z1, l1, src_=c1, dst_=z1, log_=l1)
case('decomposed', c2, z2, l2, src_=c1, dst_=z1, log_=l1)
case('composed again', c1, z1, l1, src_=c1, dst_=z1, log_=l1)
# things in the way
put(d, 'file', b'I am a file')
case('destination is a file', src, d + '/file', d + '/Lf'); print('      still there:', get(d + '/file'), os.path.exists(d + '/Lf'))
case('destination below a file', src, d + '/file/x', d + '/Lf2')
case('log is a file', src, d + '/Zf3', d + '/file'); print('      ', get(d + '/file'), os.path.exists(d + '/Zf3'))
case('source is a file', d + '/file', d + '/Zf4', d + '/Lf4'); print('      ', os.path.exists(d + '/Zf4'), os.path.exists(d + '/Lf4'))
case('source missing', d + '/gibtsnicht', d + '/Zf5', d + '/Lf5'); print('      ', os.path.exists(d + '/Zf5'), os.path.exists(d + '/Lf5'))
case('destination = source', src, src, d + '/Lf6')
case('destination in the source, through a link', src, d + '/lq/Neu', d + '/Lf7')
case('source in the destination', src, d, d + '/Lf8')
case('log in the source', src, d + '/Zf9', src + '/log')
case('log = destination', src, d + '/Z10', d + '/Z10', dst_=d + '/Z10', log_=d + '/Z10')
case('log inside the destination', src, d + '/Z11', d + '/Z11/Liste', dst_=d + '/Z11', log_=d + '/Z11/Liste')
case('destination inside the log', src, d + '/Z12/Kopie', d + '/Z12', dst_=d + '/Z12/Kopie', log_=d + '/Z12')
os.symlink(d + '/weg', d + '/dangling')
case('destination: a link that leads nowhere', src, d + '/dangling', d + '/L13'); print('      ', os.path.lexists(d + '/weg'), os.path.islink(d + '/dangling'))
case('/Volumes/NotThere', src, '/Volumes/NotThere_rv2/x', d + '/L14'); print('      ', os.path.exists('/Volumes/NotThere_rv2'))
case('empty strings', src, '', d + '/L15')
case('empty source', '', d + '/Z16', d + '/L16')
print(d)
