exec(open('/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/rv/tests/r44.py').read().split("say('verify of a list")[0].replace("place('r44')", "place('r44b')"))
# copy: one progress event per second in real life; here the tool's clock runs fast, so that 20 000 files give about 20 000 events
src = W + '/src'
for i in range(20_000): wr(src + '/d%02d/f%05d.txt' % (i % 40, i), b'%d' % i, None)
for js in (False, True):
    rc, rss, peak, ev, s = timed(['copy', src, W + '/dst_%s' % js, '--log', W + '/log_%s' % js, '--speed', 'full'] + (['--progress-json'] if js else []), dict(CLOCKX='3000')); say('   copy of 20 000 small files, json=%-5s rc %d: max RSS %6.0f MB, peak footprint %6.0f MB, %d output lines, %.0f s' % (js, rc, rss, peak, ev, s)); r = (peak, ev) if js is False else (r[0], peak, ev)
say('   growth per event: %.1f KB -> %.0f MB a day at one event per second' % ((r[1] - r[0]) * 1000 / r[2], (r[1] - r[0]) / r[2] * 86400))
say(W)
