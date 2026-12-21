exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv/k.py').read())
T = place('onlyfolders'); src, dst, log = T + '/src', T + '/dst', T + '/log'; os.makedirs(src + '/DCIM/100CANON'); os.makedirs(src + '/PRIVATE')
r = copy(src, dst, log); say('source with empty folders only: copy --verify', brief(r), [x for x in r.ev if x.get('event') in ('error', 'done', 'copied')], problems(log), result(log))
r = go(['copy', src, dst + '2', '--log', log + '2', '--speed', 'full']); say('same without --verify: rc', r.rc, problems(log + '2')); say(T)
