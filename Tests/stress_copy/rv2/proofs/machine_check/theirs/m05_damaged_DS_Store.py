# A .DS_Store with an unreadable spot: the first copy names it (DAMAGED, code 1).  From the second run on copy says 0 (nothing of it was mended),
# while copy --verify and verify say 1 for ever, and no list says why.  Also after the source can be read again.
#   cd / && /usr/bin/python3 -I m05_damaged_DS_Store.py
import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/rv2/proofs/machine_check/theirs/h.py')).read())
c = Case('ds_store'); c.put('DCIM/clip.mov', data(1, 5000)); c.put('DCIM/.DS_Store', data(2, 8192))
c.run('copy', fx='op=pread,root=src,ends=/src/DCIM/.DS_Store,from=4096,to=8192,err=5')
print('   now the source can be read again')
c.run('copy', verify=False); c.run('copy'); c.run('copy'); c.run('verify', '--fresh')
print('   last line of stdout: %s' % json.dumps({k: v for k, v in c.ev[-1].items() if v}, ensure_ascii=False)[:300]); c.manifest()
