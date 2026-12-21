#!/usr/bin/python3 -I
"""steps_patch.py NOTES.md NEW : the decisions about the pages, as docs/DESIGN_app_steps.md (what p37 changed is put in)"""
import sys
t = open(sys.argv[1], encoding='utf-8').read()
def r(a, b):
    global t
    assert t.count(a) == 1, (t.count(a), a); t = t.replace(a, b)
r('''* Programs that run as the user notice by themselves that the app is gone. The read-out, running as administrator, does not: the next start of the app
  tells it to stop (its stop file is in the record), or else nothing could go on there - unless a second copy of the app is open, which may own it.
''', '''* Programs that run as the user notice by themselves that the app is gone. The check and the read-out, running as administrator, are started with
  `--while` and the number of the app's process, and end when it is gone. One of an older version does not: the next start of the app tells it to stop
  (its stop file is in the record), or else nothing could go on there - unless a second copy of the app is open, which may own it.
''')
r('''* The check reads the disk itself. What was written in the minute before can still be in the Mac's memory only, and the check would not see it: then the look
  does not count (`Touch.justBefore`).
''', '''* The check reads the disk itself. What was written in the minute before can still be in the Mac's memory only, and the check would not see it: then the look
  does not count (`Touch.justBefore`). The check of the last look is started with `--flush` as well: macOS first writes what it still holds for this disk.
''')
open(sys.argv[2], 'w', encoding='utf-8').write(t)
