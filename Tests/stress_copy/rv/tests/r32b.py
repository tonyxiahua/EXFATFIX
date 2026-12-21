import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv/k.py')).read()); import unicodedata
# what does the copier itself write into source.json for a folder with an accent?
for form in ('NFC', 'NFD'):
    W = place('r32b_' + form); n = unicodedata.normalize(form, 'Café'); wr(W + '/' + n + '/a.mov', b'a'); r = copy(W + '/' + n, W + '/dst', W + '/log'); f = json.loads(rd(W + '/log/copy.source.json'))['folder'].split('/')[-1]; say('typed', form, '-> source.json has', 'NFC' if f == unicodedata.normalize('NFC', f) else 'NFD', '| the directory entry is', ['NFC' if x == unicodedata.normalize('NFC', x) else 'NFD' for x in os.listdir(W) if x.startswith('Caf')])
for case in ('wedding',):
    W = place('r32c'); wr(W + '/Wedding/a.mov', b'a'); r = copy(W + '/wedding', W + '/dst', W + '/log'); say('typed "wedding" for the folder "Wedding" -> source.json', json.loads(rd(W + '/log/copy.source.json'))['folder'].split('/')[-1])
