"""
mergelog.py - where a file that was checked in restored/ is now.  Read-only.

merge_restored.py --apply moves a checked file from RR/restored/<rel> to MIRROR/<rel> (its own folder in the mirror)
and logs every move in logs/merge/merge_log.tsv (on the user's word also from restored_review/ and named/, and
place_playable.py from playable_start/, logged as REPLACE_PLAYABLE).  The checks of such a file (frame checks, frame-counter checks) were
made for the restored/ path; a move does not change the content, so they still hold for the file in the mirror as
long as its size is the one that was moved.

  from mergelog import now_at
  cur, was = now_at(path)     # cur: where the file is now; was: the path its check records were made for
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import rescue_paths as RP          # which disks this tool works on: see rescue_paths.py
import os, re, unicodedata

RR = RP.RECOVERED; MIR = RP.DEST
LOG = RP.WORK + "/logs/merge/merge_log.tsv"
_UN = {"t": "\t", "n": "\n", "r": "\r", "\\": "\\"}


def _unesc(s):
    """undo merge_restored.esc()"""
    return re.sub(r"\\(.)", lambda m: _UN.get(m.group(1), m.group(0)), s)


def _key(rel):
    return unicodedata.normalize("NFC", rel)


MERGED = {}                                       # relative path (NFC) -> size of the file that was moved
REPLACED = set()                                  # relative paths (NFC) where a file of the mirror was swapped out
if os.path.exists(LOG):
    with open(LOG, encoding="utf-8", errors="surrogateescape") as f:
        f.readline()
        for line in f:
            t = line.rstrip("\n").split("\t")
            if len(t) >= 4 and t[1] in ("NEW", "REPLACE_EMPTY", "REPLACE_CUT", "REPLACE_PLAYABLE", "REPLACE_FINISHED"):
                k = _key(_unesc(t[2])); MERGED[k] = int(t[3])
                if t[1] != "NEW":
                    REPLACED.add(k)                   # the file that was there is kept in replaced_originals
# the folders a file can be put back from: restored/ (merge_restored.py), restored_review/ and named/ (merge_restored.py
# on the user's word), playable_start/ (place_playable.py on the user's word)
# (12-06) also finished_r3d/ (RED segments finished by r3d_finish.py, put back by place_finished_r3d.py as
# REPLACE_FINISHED), atomos_rebuilt/ and avc_rebuilt/ (new index for the part that is there, place_playable.py)
ROOTS = [RR + "/" + r + "/" for r in ("restored", "restored_review", "playable_start", "named", "finished_r3d",
                                      "atomos_rebuilt", "avc_rebuilt")]


def now_at(path):
    """(where the file is now, the path its checks were made for).  A path under one of ROOTS that is gone from there
    and was put back into its own folder (a file of the moved size is in the mirror) is now in the mirror; anything
    else is where it was."""
    for pre in ROOTS:
        if path and path.startswith(pre) and not os.path.lexists(path):
            rel = path[len(pre):]; size = MERGED.get(_key(rel))
            m = os.path.join(MIR, rel)
            if size is not None and os.path.isfile(m) and os.path.getsize(m) == size:
                return m, path
    return path, path


def swapped(mirror_path):
    """True if putting the file back swapped out a file that was in the mirror (kept in _rescue_work/replaced_originals)"""
    return mirror_path.startswith(MIR + "/") and _key(mirror_path[len(MIR) + 1:]) in REPLACED
