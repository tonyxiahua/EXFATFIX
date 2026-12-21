# the ordinary way in the app, nothing changed in the settings (Trash is copied by default): the copied Trash folder is thrown away and the
# Trash on the source emptied; then the copy is run again to catch up
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/lists_check/theirs/lib.py')).read())
d = newdir('own7', SCR); s, t, l = d + '/src', d + '/dst', d + '/log'
for i in range(5): put(s, 'film/%d.mov' % i, bytes([65 + i]) * 5000, mtime=1_700_000_000 + i)
put(s, '.Trashes/501/old clip.mov', b'rubbish' * 500, mtime=1_690_000_000); put(s, '.Trashes/501/old 2.mov', b'rubbisz' * 500, mtime=1_690_000_100)
r = new(s, t, l); print('1 ', brief(r)[:120], sorted(os.listdir(t)))
os.rename(t + '/原盘废纸篓里的文件', d + '/in the Trash of the other disk'); os.makedirs(d + '/emptied'); os.rename(s + '/.Trashes/501', d + '/emptied/501'); os.makedirs(s + '/.Trashes/501')
put(s, 'film/new.mov', b'new' * 2000)
for k in (2, 3, 4):
    r = new(s, t, l); v = r.last('verified'); c = r.last('finished') or r.last('copied')
    print(k, brief(r)[:150], 'badCopies in the app (verify.problems) =', v.get('problems'))
print('   a new place: rc', new(s, d + '/dst2', d + '/log2').rc, '| what the source has is in the copy and right:', compare(s, t) == [])
