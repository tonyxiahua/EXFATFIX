# the first run copied something, the person takes it out of the copy and leaves it out from then on (the disk's Trash: "不拷" in the app; --skip)
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('c02', SCR)
def say(t, r, w):
    ps = [q for q in probs(w + '/log') if q[0] != 'same_disk']
    print('  %-52s %s' % (t, brief(r)[:210]))
    for q in ps[:4]: print('        ', q[0], '|', q[1][:120], '|', q[2][:60])
    bad = [q for q in verified(w + '/log') if q[0] not in ('OK', 'GONE')]
    if bad: print('         the check says', [(q[0], q[3][:50]) for q in bad[-3:]])
def make(w):
    s = w + '/src'
    for n in ('film/a.mov', 'film/b.mov', 'cache/1.tmp', 'cache/2.tmp', '.Trashes/501/old clip.mov', '.Trashes/501/old folder/x.mov'): put(s, n, n.encode() * 30)
    return s
TR = '原盘废纸篓里的文件'
for what, opt, folder in (('Trash copied, taken out of the copy, then --no-trash', ['--no-trash'], TR), ('folder copied, taken out of the copy, then --skip', ['--skip', 'cache'], 'cache')):
    for taken in (True, False):
        for maker in ((new, old) if folder != TR else (new,)):
            w = newdir('w', d); s = make(w); t, l = w + '/dst', w + '/log'
            print('==', what if taken else what.replace('taken out of the copy', 'still there'), '(begun by %s)' % ('1.2.2' if maker is new else '1.2.1'))
            say('first run, everything', maker(s, t, l), w) if maker is new else print('  first rc', maker(s, t, l).rc)
            if taken: os.rename(t + '/' + folder, w + '/taken out')
            say('second run ' + ' '.join(opt), new(s, t, l, more=opt), w)
            say('third run ' + ' '.join(opt), new(s, t, l, more=opt), w)
            v = check(t, l); print('   verify alone: rc', v.rc, v.out.strip().split('\n')[-1][:140])
            if taken:
                w2 = newdir('w', d); r = new(s, w2 + '/dst', w2 + '/log', more=opt); say('for comparison: a new place, %s from the start' % opt[0], r, w2)
print(d)
