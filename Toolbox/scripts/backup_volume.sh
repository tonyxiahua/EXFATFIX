#!/bin/zsh
# backup_volume.sh - copy everything on one disk into a folder on another disk, then re-read the whole copy from that
# disk and compare it with the checksums taken while reading the source.
#   1. rescue_copy.py  SHA-256 of every file from the bytes read off the source; Finder tags/labels kept (--xattrs);
#                      the source is paced 5 s on / 2 s off while someone uses the Mac, full speed after 5 min idle
#   2. verify_copy.py  reads the destination only
# The source is only read.  After any interruption, or when something was found wrong, just run it again: both steps go
# on where they stopped, and what failed or was found wrong is copied again.
#
#   backup_volume.sh SOURCE_VOLUME DEST_FOLDER [--skip-path FOLDER]...
#
# DEST_FOLDER must be new or empty, or be the one that this backup was writing to before.  It should lie on another
# physical disk than SOURCE_VOLUME; the copier warns if it does not.
# Always left out: the system folders .Spotlight-V100 .fseventsd .Trashes .TemporaryItems "System Volume Information".
# (.Trashes holds what was put into the Trash on that disk: take out of the Trash first what you want to keep.)
# --skip-path FOLDER (relative to the source): leave a folder out, e.g. one that exists only where the Mac misreads
# the disk (what it seems to hold is other data; the disk check report lists such folders).
# Logs: $RESCUE_WORK/logs/backup_<source name>_<id of the disk>/ (RESCUE_WORK defaults to $RESCUE_DEST/_rescue_work).
# Speed: the first word of speed.txt in that folder (auto | duty | full | pause), re-read every 15 s.
#
# Ends with 0 only if everything on the source is in the copy and was found right when it was read back.
# 1 = finished, but something could not be copied (completely); 2 = an error, or the check found something wrong;
# 3 = stopped before the end; 4 = nothing started; 9 = already running.

SRC=${1:?source volume, e.g. /Volumes/OldDisk}
DST=${2:?destination folder on another disk, e.g. /Volumes/NewDisk/OldDisk}
shift 2
skip=()
while (( $# )); do
  if [[ $1 == --skip-path && -n $2 ]]; then
    skip+=(--skip-path "$2"); shift 2
  else
    print -u2 -- "unknown argument: $1"; exit 4
  fi
done
SRC=${SRC:A}; DST=${DST:A}
TOOLS=${0:A:h}
W=${RESCUE_WORK:-${RESCUE_DEST:?set RESCUE_DEST (the healthy disk) or RESCUE_WORK (where the logs go)}/_rescue_work}
PY=(/usr/bin/python3 -I -B)
cd /

if [[ ! -d $SRC || ! -d ${DST:h} ]]; then
  print -u2 -- "$SRC or ${DST:h} is not there - nothing started"; exit 4
fi
# two disks often have the same name: the log folder carries the id of the disk
ID=$($PY -c 'import importlib.util as u, sys
s = u.spec_from_file_location("rc", sys.argv[1]); m = u.module_from_spec(s); s.loader.exec_module(m)
v = m.volume_of(sys.argv[2])[0]; print(v.uuid or f"{v.fstype}-{v.size}")' $TOOLS/rescue_copy.py $SRC) || exit 4
L=$W/logs/backup_${SRC:t}_${ID[1,8]}
OLD=$W/logs/backup_${SRC:t}                      # the name used before 2026-12-11
if [[ ! -d $L && -f $OLD/copy.manifest.tsv ]] && { [[ ! -f $OLD/copy.source.json ]] || grep -qF -- "$ID" $OLD/copy.source.json }; then
  L=$OLD
fi
mkdir -p $L || { print -u2 -- "cannot make the log folder $L"; exit 4 }
say() { print -r -- "$(date '+%Y-%m-%d %H:%M:%S') $*" | tee -a $L/relay.log }

# the lock belongs to this process: after a crash or a power cut nothing of it is left
zmodload zsh/system
: >> $L/relay.running || { print -u2 -- "cannot write in $L"; exit 4 }
if ! zsystem flock -t 0 -f lockfd $L/relay.running 2>/dev/null; then
  say "another backup_volume.sh is already working on this disk - not starting a second one"
  exit 9
fi
child=""
# an interrupt stops the running step cleanly (both tools keep what they have done and can be resumed)
trap 'say "interrupted"; [[ -n $child ]] && kill -TERM $child 2>/dev/null && wait $child; exit 3' INT TERM HUP
run() {
  "$@" &
  child=$!
  wait $child
  local rc=$?
  child=""
  return $rc
}
caffeinate -ims -w $$ &          # keep the Mac awake for as long as this script lives

if [[ -d $DST && -n "$(ls -A $DST | head -1)" ]] && ! grep -qF -- "-> $DST)" $L/relay.log 2>/dev/null; then
  say "$DST is not empty, and this backup has not written to it before - give a new or an empty folder"
  exit 4
fi

say "logs, and speed.txt: $L"
say "copy: start ($SRC -> $DST)"
run $PY $TOOLS/rescue_copy.py $SRC $DST $L --tag copy --xattrs --verified $L/verify/verify.verified.tsv \
    --duty 5:2 --idle-full 300 --speed-file $L/speed.txt \
    --skip-root .Spotlight-V100 --skip-root .fseventsd --skip-root .Trashes --skip-root .TemporaryItems \
    --skip-root "System Volume Information" $skip \
    >> $L/copy.stdout 2>&1
rc=$?
say "copy: ended with code $rc; last line: $(tail -1 $L/copy.stdout | cut -c1-500)"
if (( rc == 3 )); then
  say "RESULT: stopped before the end - run this again to go on"; exit 3
elif (( rc != 0 && rc != 1 )); then
  say "RESULT: the copy broke off - it is NOT complete.  See the line above, then run this again"; exit 2
fi

say "verify: start (reads $DST only)"
run $PY $TOOLS/verify_copy.py $L/copy.manifest.tsv $DST $L/verify --tag verify \
    >> $L/verify.stdout 2>&1
vrc=$?
say "verify: ended with code $vrc; $(tail -1 $L/verify/verify.log | cut -c1-400)"
if (( vrc == 3 )); then
  say "RESULT: the check was stopped before the end - run this again to go on"; exit 3
elif (( rc == 0 && vrc == 0 )); then
  say "RESULT: everything is in the copy, and all of it was read back from the disk and found right"; exit 0
fi
say "RESULT: the copy is NOT complete or not right - do not erase the source."
(( rc )) && say "  what could not be copied, or only in part: $L/copy.problems.tsv"
(( vrc )) && say "  what the check found: $L/verify/verify.log"
say "  run this again: what failed or was found wrong is copied again"
exit $(( vrc ? 2 : 1 ))
