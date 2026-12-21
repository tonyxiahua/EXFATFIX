exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv/k.py').read())
W = place('r06'); rnd = random.Random(106); src, dst, log = W + '/src', W + '/dst', W + '/log'
g = wr(src + '/a.mov', rnd.randbytes(1_000_000)); wr(src + '/b.txt', b'b')
r = copy(src, dst, log, 'pread|p=/src/a.mov|a=40960|b=45056|err=5'); say('run 1', brief(r)); say('  ', problems(log))
open(src + '/a.mov', 'wb').close()
r = copy(src, dst, log); say('run 2', brief(r)); say('  ', problems(log), result(log)); d = rd(dst + '/a.mov'); say('   zeros in the copy:', d[40960:45056] == bytes(4096), len(d)); say('   manifest', manifest(log))
v = verify(dst, log); say('verify rc', v.rc, v.out.strip()); 
r = copy(src, dst, log, verify=False); say('run 3 without verify', brief(r)); say('  ', problems(log), result(log)); say(W)
