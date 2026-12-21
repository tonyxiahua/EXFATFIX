exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv2/proofs/reader_check/c.py').read())
# The person goes on working in the copy; the next copy run notes that this file is the person's own (line YOURS).  Later it gets lost.  What does verify say?
P = lambda log: [p for p in problems(log) if p[0] != 'same_disk']
W = newdir('r12', SCR); R = random.Random(12); src, dst, log = W + '/src', W + '/dst', W + '/log'
for n in ('edit.prproj', 'notes.txt', 'film.mov'): put(src, 'Job/' + n, R.randbytes(3000))
r = run(copy_args(src, dst, log)); print('copy + verify:', brief(r))
with open(dst + '/Job/edit.prproj', 'ab') as f: f.write(b'the cut of three weeks')
time.sleep(2.2)
r = run(copy_args(src, dst, log)); print('copy + verify again:', brief(r), P(log))
r = run(['verify', dst, '--log', log, '--fresh']); print('verify, all is there: rc=%d %s' % (r.rc, r.out.strip()))
os.rename(dst + '/Job/edit.prproj', W + '/lost edit.prproj'); print('edit.prproj is gone; in the copy:', tree(dst))
r = run(['verify', dst, '--log', log, '--fresh']); print('verify: rc=%d %s' % (r.rc, r.out.strip()))
r = run(copy_args(src, dst, log)); print('copy + verify:', brief(r), P(log), tree(dst), os.path.getsize(dst + '/Job/edit.prproj'))
