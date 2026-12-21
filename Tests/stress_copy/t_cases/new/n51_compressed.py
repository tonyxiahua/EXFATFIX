exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/t_cases/c.py').read())
# Source files that macOS stores compressed (apps, system files), and one with an AppleDouble file beside it: content, marks, attributes
W = newdir('n51', SCR + '/new'); src, dst, log = W + '/src', W + '/dst', W + '/log'; text = b''.join(b'%d line of a project file\n' % i for i in range(200_000))
put(W + '/plain', 'App/big.txt', text); put(W + '/plain', 'App/small.txt', text[:3000]); setx(W + '/plain/App/big.txt', 'com.apple.metadata:_kMDItemUserTags', b'tag')
print(subprocess.run(['/usr/bin/ditto', '--hfsCompression', W + '/plain', src], stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode())
put(src, 'App/clip.mov', b'clip' * 500); setx(src + '/App/clip.mov', 'com.apple.metadata:_kMDItemUserTags', b'red'); put(src, 'App/._clip.mov', b'\x00\x05\x16\x07' + bytes(100))
flags = {f: hex(os.lstat(src + '/App/' + f).st_flags) for f in os.listdir(src + '/App')}; print('flags on the source:', flags, '| blocks:', {f: os.lstat(src + '/App/' + f).st_blocks for f in os.listdir(src + '/App')})
r = run(copy_args(src, dst, log)); print(brief(r), [p for p in problems(log) if p[0] != 'same_disk'], '| as the source:', compare(src, dst)); print('flags in the copy:', {f: hex(os.lstat(dst + '/App/' + f).st_flags) for f in os.listdir(dst + '/App')})
r = run(copy_args(src, dst, log)); print('again:', brief(r))
