exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/review2/machine/machine.py').read().replace("if __name__ == '__main__':", "if False:"))
if __name__ == '__main__':
    fs = sys.argv[1].split(','); want = (sys.argv[2:] or [None])[0]
    for f in fs:
        t = time.time(); g = shrink(f if '/' in f else OUT + '/fail_' + f + '.json', want)
        if g: show(g[1])
        else: print(f, 'did not come again')
        print('-' * 60, '%.0f s' % (time.time() - t)); sys.stdout.flush()
