import os as _os_env; _EXFAT_STRESS_HOME = _os_env.environ.get("EXFAT_STRESS_HOME") or _os_env.sys.exit("set EXFAT_STRESS_HOME first, see Tests/README.md"); _EXFAT_WORK_VOLUME = _os_env.environ.get("EXFAT_WORK_VOLUME") or _os_env.sys.exit("set EXFAT_WORK_VOLUME first, see Tests/README.md")
exec(open((_EXFAT_STRESS_HOME + '/t_cases/new/n16_identity.py')).read().split("delay = ';op")[0])
delay = ';op=pread,root=src,err=0,delay=300'
for k in range(0, 9): scen('the %d. look at the UUID fails once (EIO)' % (k + 1), ('op=getattrlist,exact=' + _EXFAT_WORK_VOLUME + ',err=5,skip=%d,count=1') % k + delay, secs=25)
