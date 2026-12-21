#!/usr/bin/python3 -I
"""mk_mini.py PKG NEWPKG : the same copier with sizes and waiting times from the environment (XD_CHUNK, XD_SMALL, XD_TINY, XD_TIME), as the reviewer
had it for the random machine: films of 32 KB count as large ones, and nothing waits for seconds."""
import os, re, shutil, sys
A, B = sys.argv[1:]
assert B.startswith('/') and not os.path.exists(B)
os.makedirs(B); shutil.copy2(A + '/Package.swift', B); shutil.copytree(A + '/Sources', B + '/Sources'); shutil.copytree(A + '/Tests', B + '/Tests')
open(B + '/Sources/ExFATCore/XD.swift', 'w').write('''import Foundation
// only in the second binary for tests: sizes and waiting times from the environment
func xdInt(_ n: String, _ d: Int) -> Int { ProcessInfo.processInfo.environment[n].flatMap { Int($0) } ?? d }
func xdNum(_ n: String, _ d: Double) -> Double { ProcessInfo.processInfo.environment[n].flatMap { Double($0) } ?? d }
/// all waiting times are multiplied by this
let xdTime = xdNum("XD_TIME", 1)
''')
def change(f, pairs):
    p = B + '/Sources/ExFATCore/' + f; t = open(p, encoding='utf-8').read()
    for a, b, n in pairs:
        k = len(re.findall(a, t)); assert k == n, (f, a, k, n)
        t = re.sub(a, b, t)
    open(p, 'w', encoding='utf-8').write(t)
change('Copier.swift', [
    (r'static let chunk = 8 << 20', 'static let chunk = xdInt("XD_CHUNK", 8 << 20)', 1),
    (r'static let small = 256 << 10', 'static let small = xdInt("XD_SMALL", 256 << 10)', 1),
    (r'static let tiny = 4096', 'static let tiny = xdInt("XD_TINY", 4096)', 1),
    (r'public var (settle|backFor|poll|retry|folder) = ([0-9.]+) ', r'public var \1 = \2 * xdTime ', 4),
    (r'public var poll = 0\.5\n', 'public var poll = 0.5 * xdTime\n', 1),
    (r'min\(left, 0\.25\)', 'min(left, 0.25 * xdTime)', 2), (r't - troubleAt > 15 \{', 't - troubleAt > 15 * xdTime {', 1),
    (r'monotonic\(\) - seenAt > 1 \{', 'monotonic() - seenAt > 1 * xdTime {', 1)])
change('Destination.swift', [
    (r'Thread\.sleep\(forTimeInterval: 0\.05\)', 'Thread.sleep(forTimeInterval: 0.05 * xdTime)', 1),
    (r'var wait = 0\.05', 'var wait = 0.05 * xdTime', 1), (r'if wait > 1 \|\|', 'if wait > 1 * xdTime ||', 1),
    (r'var waits = \[0\.3, 0\.7, 2\.0\]', 'var waits = [0.3 * xdTime, 0.7 * xdTime, 2.0 * xdTime]', 1),
    (r'Thread\.sleep\(forTimeInterval: 0\.1\)', 'Thread.sleep(forTimeInterval: 0.1 * xdTime)', 1)])
def show(f, a):
    t = open(B + '/Sources/ExFATCore/' + f, encoding='utf-8').read()
    for i, l in enumerate(t.split('\n'), 1):
        if re.search(a, l): print('%s:%d: %s' % (f, i, l.strip()[:200]))
for f in ('Copier.swift', 'Destination.swift'): show(f, r'sleep\(|nap\(|monotonic\(\) - |now - |waited')
