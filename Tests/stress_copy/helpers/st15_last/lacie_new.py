# looks only: what was added to or changed on the LaCie since the last comparison with the backup (names, sizes, dates; nothing is opened)
import os as _os_env; _EXFAT_REAL_SOURCE = _os_env.environ.get("EXFAT_REAL_SOURCE") or _os_env.sys.exit("set EXFAT_REAL_SOURCE first, see Tests/README.md")
import os, sys, time, datetime
root = (_EXFAT_REAL_SOURCE); since = datetime.datetime(2026, 12, 11, 13, 52).timestamp(); t0 = time.time(); n = 0; new = []; bad = []
def err(e): bad.append(str(e))
for r, ds, fs in os.walk(root, onerror=err):
    if r == root: ds[:] = [d for d in ds if d not in ('.Spotlight-V100', '.fseventsd', '.Trashes', '.TemporaryItems', '.DocumentRevisions-V100')]
    for f in fs + ds:
        p = os.path.join(r, f)
        try: s = os.lstat(p)
        except OSError as e: bad.append(str(e)); continue
        n += 1
        if max(s.st_mtime, s.st_birthtime) > since: new.append((time.strftime('%m-%d %H:%M', time.localtime(max(s.st_mtime, s.st_birthtime))), s.st_size, p[len(root) + 1:]))
print(n, 'items looked at in %.0f s;' % (time.time() - t0), len(new), 'new or changed since 12-11 13:52;', len(bad), 'errors')
for x in sorted(new)[:40]: print('  ', *x)
for x in bad[:5]: print('   error', x[:200])
