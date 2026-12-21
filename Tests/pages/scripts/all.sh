#!/bin/zsh
# all.sh OUT [SCENARIO ...]: builds the tests with the app's sources as they are now (folder PKG), makes the disks in OUT if they are
# not there yet, and runs every scenario, or the named ones; prints what is wrong and the sums.  A scenario can run once in an OUT.
#   PKG=FOLDER   the project, or a copy of it that is being worked on (else the project itself); it is only read
#   SCRATCH=FOLDER  for the files of the build (else the Mac's own folder for passing things)
#   NOBUILD=1    with the programs that are in OUT/bin already
#   LANES=4      so many side by side, each in a folder of its own in OUT
#   KEEP=FOLDER  what a scenario has left is moved there when it is over, for an OUT on a small disk
# On the Mac's own disk, which is much faster, OUT has to go by its link: "/Volumes/Macintosh HD/private/tmp/...".  Only "macnotes" does not work
# there (macOS tells of changes by another path): it runs in pages/runs then.
D=${0:A:h}
B=${SCRATCH:-${${TMPDIR:-/private/tmp}%/}/exfatdoctor_tests}/pages
[[ $1 == /Volumes/* ]] || { echo "all.sh OUT [SCENARIO ...]   (OUT: a whole path, in /Volumes)"; exit 2 }
O=$1; shift
mkdir -p $O/bin; cd /
if [[ -z $NOBUILD ]]; then
  zsh $D/build.sh ${PKG:=/Volumes/Rescue/_rescue_work/ExFATDoctor} $B > $O/build.txt 2>&1
  grep -q "^Build complete" $O/build.txt || { cat $O/build.txt; exit 1 }
  grep -E "warning|error" $O/build.txt | grep -v deprecated
  # (the next build must not disturb this run)
  cp -p $B/build/release/PageTest $B/build/release/exfat-doctor $O/bin/
fi
export BIN=$O/bin
[[ -d $O/img ]] || { /usr/bin/python3 -I -B $D/mk.py $O && /usr/bin/python3 -I -B $D/mk_mine.py $O && /usr/bin/python3 -I -B $D/mk_mixed.py $O $D && /usr/bin/python3 -I -B $D/mk_hollow.py $O $D } || exit 1
typeset -a todo
todo=("healthy" "grown" "maconly" "threesome" "swap" "sametarget" "relaunch check_A" "relaunch B" "relaunch A" "relaunch A_used" "prefix check" "prefix RAID"
      "dropfolders" "droplater" "orphan" "readout_one" "readout_folders" "readout_gone" "problems" "nocheck" "nocheck_plain" "day2 day1" "day2 day2" "badspot" "partly" "hit"
      "trash" "trash_off" "trash_refused" "unplug" "samedisk" "smallok" "smallbad" "smallbad_again check" "smallbad_again later" "cut"
      "partmap" "partmap_ctl" "newfile" "whilecopy" "recheck" "checked_after" "secondcheck" "verifyunplug" "replug first" "replug second" "moved" "emptied" "donebytes"
      "wrongtarget" "targetfull" "targetgone" "targetgone_checking" "noperm" "killed" "quit start" "quit later" "entrybad" "small" "twodisks" "twojobs" "readfirst" "stopread" "readfull"
      "oldlists" "oldspace" "oldother" "ownfolder first" "ownfolder second" "kinds" "notes" "renamed" "space2" "targetaway" "killcheck" "comesback" "dumb" "threads"
      "samespace" "freechanged" "changing" "lookstop" "silent" "silent_target" "filled" "readout_bad" "lookquit start" "lookquit later" "verifystop" "verifyquit start" "verifyquit later" "readquit start" "readquit again" "closed first" "closed second" "resume first" "resume second"
      "changed_since first" "changed_since second" "awaystart first" "awaystart second" "targetrenamed" "nokey first" "nokey second" "reportgone" "password" "renamecopy" "deleted"
      "settled first" "settled second" "nouuid" "nouuid_renamed" "twins" "elsewhere"
      "goneboth" "wrongcopy" "wrongcopy_again" "shorter"
      # (Second.swift)
      "k_half first" "k_half second" "k_gone_two" "k_gone_once" "half_words" "closed_since" "k_half_renamed" "k_damaged_deleted" "k_overwritten" "k_overwritten2" "k_orphan"
      "k_zero" "k_folder" "k_many_gone" "k_partly" "recount" "recount_fails" "k_theirs" "k_filled" "read_partly"
      "k_same_place one" "k_same_place next_day" "k_same_place3 one" "k_same_place3 next_day" "k_same_place2" "k_read_place one" "k_read_place next_day"
      "k_edit" "k_after_green" "macnotes" "oldlook" "renamed_after" "k_unflushed" "countstop" "slowlook" "slowcount" "k_third"
      "k_partition" "k_two_of_one_name" "same_name_target"
      "k_norecord" "k_norecord_read" "read_byhand" "read_nothing" "k_list" "k_read_away" "read_unplugged" "second_copy_alone" "retry_read_away" "retry_lacks_more" "retry_spoiled" "k_target_erased" "k_two first" "k_two second"
      "k_kept first" "k_kept second" "k_sourcejson" "k_huge" "k_report first" "k_report second" "k_clock first" "k_clock second"
      "k_tz tokyo" "k_tz shanghai" "k_tz restart" "k_zone tokyo" "k_zone shanghai" "k_twins first" "k_twins second"
      "k_oldread" "k_readbefore" "k_trash_other"
      # (Third.swift)
      "u_unchecked" "u_recheck" "u_lookat" "u_elsewhere" "u_fat" "u_checkfails" "u_read_moved" "u_read_away" "u_refused" "u_part1" "u_files"
      "u_quit first" "u_quit second" "u_quit_renamed first" "u_quit_renamed second" "u_between" "u_stopped" "u_partlyseen"
      # (Fourth.swift)
      "x_two_gone" "x_two_refused" "x_away_title" "x_away_anew" "x_grown" "x_threesome" "x_maconly" "x_twopart_folder" "x_between_part" "x_between_gone" "x_fine" "x_changed"
      "x_orphan" "x_small" "x_forget" "x_forget_U" "x_into_U" "x_between_forget" "x_twice" "x_taken" "x_trash_badge" "x_notice"
      "x_hole" "x_hole_first" "x_low_folder" "x_low_folder_first" "x_mixed" "x_again_stop" "x_part1_off" "x_part1_target_off"
      "x_key_nil" "x_dim" "x_one_folder" "x_small_disturbed" "x_again_stop2" "x_T_dead" "x_T_dead_one" "x_T_dead_old" "x_T_dead_first" "x_T_dead_low" "x_hole_T" "x_bad_copy"
      "x_missing_after" "x_trash_hidden" "x_T_dies_later" "x_T_dies_back back" "x_T_dead_refused" "x_T_refused_back back"
      "x_known_gap_away" "x_known_gap_away again" "x_known_gap_away back" "x_dim_anew" "x_closed_first" "x_read_nowhere" "x_bad_one" "x_bad_one_read" "x_bad_one_both" "x_bad_hidden" "x_bad_hidden_first"
      "x_hollow" "x_hollow_both" "x_closed_row" "x_closed_row_mixed")
(( $# )) && todo=($@)
there() { mkdir -p $1; ln -sfh $O/img $1/img; ln -sfh $O/shown $1/shown }
lane() {
  local o=$1 t l r; integer i; shift
  for (( i = 1; i <= $#; i++ )); do
    t=${argv[i]}; r=$o
    if [[ $t == macnotes && $o == "/Volumes/Macintosh HD/"* ]]; then r=${D:h}/runs/macnotes_$(date +%m%d_%H%M%S); there $r; fi
    nice -n 5 zsh $D/run.sh $r ${=t} > $o/last.txt 2>&1
    grep -E "WRONG|^!!|rror:" $o/last.txt | cut -c1-400
    l=$(grep -E "^###.*wrong" $o/last.txt | tail -1)
    [[ -n $l ]] && echo $l || { echo "### $t: no result, 1 wrong"; tail -3 $o/last.txt }
    [[ -n $KEEP && $r == $o && ${t%% *} != ${${argv[i+1]}%% *} ]] && { mkdir -p $KEEP; chmod -R u+rwX $o/${t%% *}; mv $o/${t%% *} $KEEP/ }
  done
}
integer n=${LANES:-1} i=0 k
if (( n == 1 )); then lane $O $todo | tee $O/sums.txt; else
  # (the phases of a scenario belong together)
  typeset -A where; typeset -a mine
  for t in $todo; do [[ -n ${where[${t%% *}]} ]] || where[${t%% *}]=$((i++ % n)); done
  for (( k = 0; k < n; k++ )); do
    o=$O/lane_$k; there $o
    mine=(); for t in $todo; do (( ${where[${t%% *}]} == k )) && mine+=$t; done
    lane $o $mine > $o/sums.txt &
  done
  wait
  cat $O/lane_*/sums.txt | tee $O/sums.txt
fi
awk '/^###.*wrong$/ { if ($0 ~ /no result/) w++; else { o += $(NF-3); w += $(NF-1) } } END { print "all: " o + 0 " ok, " w + 0 " wrong"; exit w > 0 }' $O/sums.txt
