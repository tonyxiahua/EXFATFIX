exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/t_cases/sweep/s.py').read())
# kill -9 / SIGTERM just before and just after every single call; then the same command again
big = sys.argv[1] == 'big'; S = world(big); n = dict(src=256, dst=267, log=182) if big else dict(src=238, dst=239, log=157)
def jobs(sig):
    j = [('op=*,root=src,nth=%d,err=0,sig=%d' % (k, sig), None) for k in range(1, n['src'] + 1)]
    for root in ('dst', 'log'):
        for k in range(1, n[root] + 1): j += [('op=*,root=%s,nth=%d,err=0,sig=%d' % (root, k, sig), None), ('op=*,root=%s,nth=%d,after=1,err=0,sigafter=%d' % (root, k, sig), None)]
    return j
sweep('kill_' + sys.argv[1], S, jobs(9), par=48, expect=(-9,)); sys.stdout.flush()
sweep('term_' + sys.argv[1], S, jobs(15), par=48)
