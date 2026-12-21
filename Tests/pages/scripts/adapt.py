#!/usr/bin/python3
"""adapt.py: the page tests of 1.2.2, made to fit the pages of 1.4 (run once; it was run on fresh copies).

The scenarios stay as they are.  What they call `Page` is `Seen` here (the app has a view of that name now), buttons and
headings have the words of 1.4, and every page that a scenario prints is also looked at as a whole (Seen.holds).
"""
import re, os
D = os.path.dirname(os.path.abspath(__file__)) + '/'
words = [
    ('"查看问题清单"', '"看问题清单"'), ('hasPrefix("查看")', 'hasPrefix("看")'),
    ('"选择目标文件夹…"', '"选个文件夹…"'), ('"已停止"', '"停在这里了"'),
    ('先点“停止”', '先点“停下”'), ('第 3 步都读出来了', '都直接从盘上读出来了'),
    ('contains("都读出来了")', 'contains("都直接从盘上读出来了")'),
]
for f in ('Scenarios', 'Reviewed', 'LastLook', 'Second', 'Mine', 'main'):
    s = open(D + f + '.swift', encoding='utf8').read()
    s = re.sub(r'\bPage\.', 'Seen.', s)
    for a, b in words:
        s = s.replace(a, b)
    s = s.replace('CopyProgressView(', 'CopyStory(').replace('ExtractProgressView(', 'ReadOutStory(')
    s = s.replace('VolumeRow(state: s).status', 's.status')
    if f == 'main':
        i, j = s.index('    if let r = s.report {\n        let f = Finding.summary'), s.index('    } else { print("   report: none"')
        s = s[:i] + '''    if let r = s.report {
        print("   report:", r.verdict.title, "| hidden", r.totals.hiddenFiles, "unread", r.unreadFolders, "unclaimed", r.unclaimedBytes, "| found:", r.findings.main.map(Seen.text).joined(separator: " ; "))
''' + s[j:]
        i, j = s.index('    let v = VolumeView(state: s), file'), s.index('func sums()')
        s = s[:i] + '''    // the three steps as the person would see them, and the one that is on the screen
    let at = s.step
    for g in Stage.allCases where s.isOpen(g) {
        s.go(g)
        print("   \\(g.title): " + Seen.text(s))
        Seen.holds(s, title)
    }
    s.step = at
    Seen.holds(s, title)
}

''' + s[j:]
    open(D + f + '.swift', 'w', encoding='utf8').write(s)
    print(f, 'ok')
