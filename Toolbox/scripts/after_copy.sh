#!/bin/zsh
# after_copy.sh - relay: when the main copy (rescue_copy.py, PID given) has finished normally,
#   1. recover what lies in the free space of the source   (carve_free.py, reads the source raw, writes to the healthy disk)
#   2. re-read the main copy on the healthy disk and compare it with the checksums taken from the source   (verify_copy.py)
# Nothing here writes to the source.  Everything is resumable: starting this script again goes on where it stopped.
#
#   after_copy.sh COPIER_PID
#
# Needs RESCUE_DEST and EXFAT_DEVICE set (see rescue_paths.py).

COPY_PID=${1:?copier pid}
DEST=${RESCUE_DEST:?set RESCUE_DEST - the healthy disk the copy goes to}
W=${RESCUE_WORK:-$DEST/_rescue_work}
DEV=${EXFAT_DEVICE:?set EXFAT_DEVICE - the raw device of the damaged disk (diskutil list shows it, e.g. /dev/rdisk5s2)}
OUT=${RESCUE_RECOVERED:-$DEST/_Recovered_from_FreeSpace}
TOOLS=${0:A:h}
LOG=$W/logs/after_copy.log
LOCK=$W/logs/after_copy.running
PY=(/usr/bin/python3 -I -B)

say() { print -r -- "$(date '+%Y-%m-%d %H:%M:%S') $*" | tee -a $LOG }

# the lock belongs to this process: after a crash or a power cut nothing of it is left
zmodload zsh/system
: >> $LOCK || exit 4
if ! zsystem flock -t 0 -f lockfd $LOCK 2>/dev/null; then
  say "another after_copy.sh is already running - not starting a second one"
  exit 9
fi
child=""
# an interrupt stops the running step cleanly (both tools finish the file they are in and can be resumed)
trap 'say "interrupted"; [[ -n $child ]] && kill -TERM $child 2>/dev/null && wait $child; exit 130' INT TERM HUP
run() {
  "$@" &
  child=$!
  wait $child
  local rc=$?
  child=""
  return $rc
}
caffeinate -ims -w $$ &          # keep the Mac awake for as long as this script lives

cd /
say "relay started; waiting for the main copy (pid $COPY_PID)"
while ps -p $COPY_PID -o command= 2>/dev/null | grep -q rescue_copy.py; do
  sleep 60
done
last=$(tail -1 $W/logs/copy_main.log)
say "main copy process has ended; its last log line: ${last[1,300]}"
if [[ $last != *" FINISHED "* ]]; then
  say "the main copy did NOT finish normally - recovery is not started automatically"
  exit 3
fi
if [[ $last == *'"problems": '[1-9]* ]]; then
  say "NOTE: some items could not be copied, or only in part - see copy_main.problems.tsv; starting the copy again tries them again"
fi

# ---------------------------------------------------------------- 1. free-space recovery
if [[ ! -r $DEV ]]; then
  say "cannot read $DEV (the read permission is lost after re-plugging or a restart) - recovery not started"
  rc=4
else
  mkdir -p $OUT $W/logs/carve1
  rc=1; try=0
  while (( rc != 0 && rc != 3 && try < 3 )); do
    try=$((try + 1))
    say "free-space recovery: start (attempt $try)"
    run $PY $TOOLS/carve_free.py $DEV $W/logs/dualwalk1 $W/logs/analysis2/free_survey.tsv \
        $W/logs/deleted1/deleted.tsv $OUT $W/logs/carve1 --tag carve1 --cutpoints $W/logs/zero1/zero_groups.tsv \
        --cut-candidates $W/logs/cut1/cut_candidates.tsv \
        >> $W/logs/carve1/carve1.stdout 2>&1
    rc=$?
    say "free-space recovery: ended with code $rc; last log line: $(tail -1 $W/logs/carve1/carve1.log | cut -c1-400)"
    (( rc != 0 && rc != 3 )) && sleep 60
  done
fi

# ---------------------------------------------------------------- 2. verify the main copy (reads the healthy disk only)
say "verification of the main copy: start"
run $PY $TOOLS/verify_copy.py $W/logs/copy_main.manifest.tsv $DEST $W/logs/verify_main --tag verify_main \
    >> $W/logs/verify_main.stdout 2>&1
vrc=$?
say "verification of the main copy: ended with code $vrc; $(tail -1 $W/logs/verify_main/verify_main.log | cut -c1-300)"
say "relay finished (recovery code $rc, verification code $vrc)"
exit $(( rc != 0 ? rc : vrc ))
