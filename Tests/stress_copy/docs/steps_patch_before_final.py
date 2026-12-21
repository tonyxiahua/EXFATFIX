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
r('''**The copy is not in its place**
''', '''**What only the person can judge**
* Something that was copied, and neither the disk nor the copy has any more (GONE_BOTH, said by the copier once): an open point with “看过了”. Something
  that was not copied and is not on the disk any more (GONE_UNCOPIED): “是我删掉的” in the list, the copy is brought up to date without it.
* Files in the copy with the content of other files (OVERWRITTEN_IN_COPY, copied before the check): named over the result and in the list. No open point:
  the content is lost, and nothing can be read out for them.

**The copy is not in its place**
''')
open(sys.argv[2], 'w', encoding='utf-8').write(t)
