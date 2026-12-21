exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/t_cases/new/n16_identity.py').read().split("delay = ';op")[0])
delay = ';op=pread,root=src,err=0,delay=300'
for k in range(0, 9): scen('the %d. look at the UUID fails once (EIO)' % (k + 1), 'op=getattrlist,exact=/Volumes/Rescue,err=5,skip=%d,count=1' % k + delay, secs=25)
