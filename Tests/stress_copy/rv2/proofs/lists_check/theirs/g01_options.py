# --skip in all spellings, unknown options, options without a value, twice, in odd places
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('g01', SCR)
src = d + '/src'
for r_ in ('a/keep.txt', 'a/Skip me.txt', 'skip dir/x.txt', 'skip dir/deep/y.txt', 'b/skip dir/z.txt', 'café/é.txt', 'q:r.txt', 'c/[1].txt', 'c/1.txt', '-dash/x', '--ddash/x', 'tail. /x', ' lead/x'): put(src, r_, r_.encode())
k = 0
def skip(*what, expect=None):
    global k; k += 1
    dst, log = d + '/dst%d' % k, d + '/log%d' % k
    r = new(src, dst, log, more=sum((['--skip', w] for w in what), []))
    gone = sorted(set(tree(src)) - set(tree(dst)))
    print('%-40s rc %s left out %s%s %s' % (ascii(what), r.rc, r.last('copied').get('skippedOther'), gone, r.err.strip()[:150]))
skip('a/Skip me.txt'); skip('/a/Skip me.txt'); skip('./a/Skip me.txt'); skip('a//Skip me.txt'); skip('a/./Skip me.txt'); skip('a/Skip me.txt/'); skip(src + '/a/Skip me.txt'); skip('a/skip me.txt')
skip('skip dir'); skip('skip dir/'); skip('skip dir/*'); skip('skip*'); skip('skip dir/deep'); skip('b/../skip dir'); skip('a', 'b', 'c')
skip('café'); skip('café/é.txt'); skip('q:r.txt'); skip('q/r.txt'); skip('c/[1].txt'); skip('-dash'); skip('--ddash'); skip('./--ddash'); skip(''); skip('/'); skip('.'); skip('tail. '); skip(' lead'); skip('lead'); skip('nothing/of/that')
def go(*a, cwd='/'):
    t0 = time.time()
    p = subprocess.Popen([EXE] + list(a), stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=PLAIN, cwd=cwd)
    r = finish(p, t0, 60)
    return r
def opt(what, *a):
    global k; k += 1
    dst, log = d + '/odst%d' % k, d + '/olog%d' % k
    a = [x.replace('SRC', src).replace('DST', dst).replace('LOG', log) for x in a]
    r = go(*a)
    print('%-46s rc %s  dst made %s  out %r err %r' % (what, r.rc, os.path.exists(dst), r.out.strip()[-120:], r.err.strip()[:120]))
opt('unknown option', 'copy', 'SRC', 'DST', '--log', 'LOG', '--sikp', 'a')
opt('--skip=a', 'copy', 'SRC', 'DST', '--log', 'LOG', '--skip=a')
opt('--log=', 'copy', 'SRC', 'DST', '--log=LOG')
opt('short -v', 'copy', 'SRC', 'DST', '--log', 'LOG', '-v')
opt('--log twice', 'copy', 'SRC', 'DST', '--log', 'LOG', '--log', 'LOG2')
opt('--verify twice', 'copy', 'SRC', 'DST', '--log', 'LOG', '--verify', '--verify')
opt('--skip at the end', 'copy', 'SRC', 'DST', '--log', 'LOG', '--skip')
opt('--skip followed by option', 'copy', 'SRC', 'DST', '--log', 'LOG', '--skip', '--verify')
opt('--log missing', 'copy', 'SRC', 'DST')
opt('--speed pause', 'copy', 'SRC', 'DST', '--log', 'LOG', '--speed', 'pause')
opt('--speed FULL', 'copy', 'SRC', 'DST', '--log', 'LOG', '--speed', 'FULL')
opt('options first', 'copy', '--log', 'LOG', '--verify', '--speed', 'full', 'SRC', 'DST')
opt('three places', 'copy', 'SRC', 'DST', 'x', '--log', 'LOG')
opt('one place', 'copy', 'SRC', '--log', 'LOG')
opt('--expected-bytes nonsense', 'copy', 'SRC', 'DST', '--log', 'LOG', '--speed', 'full', '--expected-bytes', 'viel')
opt('--expected-bytes negative', 'copy', 'SRC', 'DST', '--log', 'LOG', '--speed', 'full', '--expected-bytes', '-5')
opt('--tag with a slash', 'copy', 'SRC', 'DST', '--log', 'LOG', '--speed', 'full', '--tag', 'a/b')
opt('--tag empty', 'copy', 'SRC', 'DST', '--log', 'LOG', '--speed', 'full', '--tag', '')
opt('--tag ..', 'copy', 'SRC', 'DST', '--log', 'LOG', '--speed', 'full', '--tag', '..')
opt('--tag very long', 'copy', 'SRC', 'DST', '--log', 'LOG', '--speed', 'full', '--tag', 'x' * 300)
opt('--report missing file', 'copy', 'SRC', 'DST', '--log', 'LOG', '--report', d + '/nix.json')
opt('--control missing file', 'copy', 'SRC', 'DST', '--log', 'LOG', '--speed', 'full', '--control', d + '/nix.txt')
opt('verify unknown', 'verify', 'DST', '--log', 'LOG', '--deep')
opt('verify nothing there', 'verify', 'DST', '--log', 'LOG')
opt('COPY in capitals', 'COPY', 'SRC', 'DST', '--log', 'LOG')
opt('--help', '--help'); opt('copy --help', 'copy', '--help')
opt('source beginning with -', 'copy', '-dash', 'DST', '--log', 'LOG')
print(sorted(os.listdir(d))[:3])
print(d)
