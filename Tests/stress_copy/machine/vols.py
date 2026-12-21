# makes and detaches small RAM volumes for the tests, mounted only inside my scratch folder (nobrowse).
# usage: vols.py make NAME FS MB | vols.py detach NAME | vols.py list
import os as _os_env; _EXFAT_TEST_SCRATCH = _os_env.environ.get("EXFAT_TEST_SCRATCH") or _os_env.sys.exit("set EXFAT_TEST_SCRATCH first, see Tests/README.md")
import json, os, plistlib, subprocess, sys
S = (_EXFAT_TEST_SCRATCH + '/me_machine')
REG = S + '/volumes.json'
def sh(*a, ok=True):
    r = subprocess.run(a, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = r.stdout.decode('utf-8', 'replace')
    if ok and r.returncode != 0: raise SystemExit('%s: %s' % (a, out))
    return out
def reg():
    try: return json.load(open(REG))
    except FileNotFoundError: return {}
def save(d): json.dump(d, open(REG, 'w'), indent=1)
def info(dev): return plistlib.loads(subprocess.run(['diskutil', 'info', '-plist', dev], stdout=subprocess.PIPE).stdout)
def make(name, fs, mb):
    assert fs in ('apfs', 'apfsx', 'hfs', 'hfsx') and mb <= 800 and name.isalnum()
    mnt = '%s/vol/%s' % (S, name)
    os.makedirs(mnt, exist_ok=True); assert not os.path.ismount(mnt) and not os.listdir(mnt), mnt
    sectors = mb * 2048
    dev = [w for w in sh('hdiutil', 'attach', '-nomount', 'ram://%d' % sectors).split() if w.startswith('/dev/disk')][0]
    assert dev.startswith('/dev/disk') and dev[9:].isdigit(), dev
    # is it really the new, empty disk in memory?
    i = info(dev); assert i['VirtualOrPhysical'] == 'Virtual' and i['Size'] == sectors * 512 and i.get('WholeDisk') and not i.get('MountPoint'), i
    assert os.stat(dev).st_uid == os.getuid()
    with open('/dev/r' + dev[5:], 'rb') as f: assert not any(f.read(4 << 20)), 'not empty: ' + dev
    if fs.startswith('apfs'):
        sh('newfs_apfs', '-e' if fs == 'apfsx' else '-i', '-v', 'mem' + name, dev)
        vol = None
        for l in sh('diskutil', 'apfs', 'list').split('\n'):
            pass
        pl = plistlib.loads(subprocess.run(['diskutil', 'apfs', 'list', '-plist'], stdout=subprocess.PIPE).stdout)
        for c in pl['Containers']:
            if any('/dev/' + s['DeviceIdentifier'] == dev for s in c.get('PhysicalStores') or []): vol = '/dev/' + c['Volumes'][0]['DeviceIdentifier']
        assert vol
    else:
        sh(*(['newfs_hfs', '-J'] + (['-s'] if fs == 'hfsx' else []) + ['-v', 'mem' + name, '/dev/r' + dev[5:]]))
        vol = dev
    sh('diskutil', 'mount', 'nobrowse', '-mountPoint', mnt, vol)
    assert os.path.ismount(mnt)
    d = reg(); d[name] = dict(dev=dev, vol=vol, mnt=mnt, fs=fs, sectors=sectors); save(d)
    print(name, dev, vol, mnt)
def detach(name):
    d = reg(); v = d[name]
    if os.path.ismount(v['mnt']):
        i = info(v['vol']); assert i['MountPoint'] == os.path.realpath(v['mnt']) or i['MountPoint'] == v['mnt'], i['MountPoint']
        assert i['VolumeName'] == 'mem' + name
    i = info(v['dev']); assert i['VirtualOrPhysical'] == 'Virtual' and i['Size'] == v['sectors'] * 512, i
    print(sh('hdiutil', 'detach', v['dev'], ok=False).strip())
    if not os.path.ismount(v['mnt']): del d[name]; save(d)
if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'make': make(a[1], a[2], int(a[3]))
    elif a[0] == 'detach': detach(a[1])
    else: print(json.dumps(reg(), indent=1))
