import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/c.py')).read())
# C6/C7: a newer version of the same length on the source: is it copied?
def settimes(p, btime, mtime):
    """creation and modification date, through setattrlist"""
    class AL(ctypes.Structure): _fields_ = [('n', ctypes.c_uint16), ('r', ctypes.c_uint16), ('common', ctypes.c_uint32), ('vol', ctypes.c_uint32), ('dir', ctypes.c_uint32), ('file', ctypes.c_uint32), ('fork', ctypes.c_uint32)]
    al = AL(5, 0, 0x200 | 0x400, 0, 0, 0, 0)
    b = (ctypes.c_long * 4)(int(btime), int(btime % 1 * 1e9), int(mtime), int(mtime % 1 * 1e9))
    if _libc.setattrlist(os.fsencode(p), ctypes.byref(al), b, 32, 0) != 0: raise OSError(ctypes.get_errno(), p)
def scen(name, base, old, new):
    W = newdir('n06', base); src, dst, log = W + '/src', W + '/dst', W + '/log'
    a, b = b'A' * 300_000, b'B' * 300_000
    p = put(src, 'autosave.prproj', a); settimes(p, *old); put(src, 'other.txt', b'x')
    r = run(copy_args(src, dst, log)); print('---', name); print('   1st run:', brief(r), get(dst + '/autosave.prproj')[:1])
    os.rename(p, W + '/old version'); p = put(src, 'autosave.prproj', b); settimes(p, *new); s = os.stat(p)
    print('   new version on the source: created %+.2f s, modified %+.2f s, content B' % (s.st_birthtime - old[0], s.st_mtime - old[1]))
    r = run(copy_args(src, dst, log)); print('   2nd run:', brief(r), '-> the copy has version', get(dst + '/autosave.prproj')[:1], '| differences:', compare(src, dst))
    r = run(['verify', dst, '--log', log, '--fresh']); print('   verify --fresh: rc=%d %s' % (r.rc, r.out.strip().split('\n')[-1]))
T = 1_765_000_800
scen('a file made anew every quarter of an hour (auto-save, a log, a scheduled export)', None, (T, T), (T + 900, T + 900))
scen('... every hour, dates 0.4 s apart', SCR, (T + 0.1, T + 0.2), (T + 3600.3, T + 3600.6))
scen('control: 901 s later', None, (T, T), (T + 901, T + 901))
scen('saved again within the same second (APFS)', SCR, (T, T + 0.10), (T, T + 0.90))
scen('replaced by another file of the same length and date to the second, 0.5 s newer (APFS)', SCR, (T, T + 0.10), (T + 77, T + 0.60))
