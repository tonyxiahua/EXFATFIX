# v5_page_outage.py DIR PAGE.SH IMAGE WHO AT: the test build of the app repairs a video from a disk image (or writes to one) that is
# pulled out meanwhile.  WHO: from = the broken video lies on it, to = the repaired one goes to it, check = pulled out while the
# result is being checked.  (The helpers next to the test build are replaced by wrap.py, which pulls the image out at AT percent.)
import sys, os, subprocess, shutil
D, SH, IMG, who, at = sys.argv[1:6]; mnt = os.environ.get('MNT') or D + '/mnt'; out = D + '/pulled_%s_%s_%d' % (who, at, os.getpid()); os.makedirs(out)
r = subprocess.run(['hdiutil', 'attach', '-nobrowse', '-noverify', IMG] + ([] if os.environ.get('MNT') else ['-mountpoint', mnt]), capture_output=True, text=True); assert r.returncode == 0, r.stderr
dev = [l.split()[0] for l in r.stdout.splitlines() if l.startswith('/dev/')][0]
env = dict(os.environ, PULL_REAL=D + '/wrap', PULL_WHO='framecheck' if who == 'check' else 'untrunc', PULL_AT=at, PULL_DEV=dev, PULL_LOG=out + '/pull.log')
if not at.isdigit(): env.update(PULL_AT='0', PULL_WHEN=at)
src = mnt + '/broken.mov'
if who != 'from':
    src = D + '/out1/broken.mov'; env['TO'] = mnt + '/to_%d' % os.getpid(); os.makedirs(env['TO'])
p = subprocess.run(['/bin/zsh', SH, out, src, D + '/out1/ref.mov', '12'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
print(who, at, open(out + '/pull.log').read().strip() if os.path.exists(out + '/pull.log') else 'NOT PULLED', out)
if os.path.exists(dev): subprocess.run(['hdiutil', 'detach', dev], capture_output=True)
