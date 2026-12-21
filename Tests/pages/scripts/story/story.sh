#!/bin/zsh
# story.sh APP OUT NAME STORY [DISK] : the real app in its real window, on made-up disks (vm.dylib), worked with the mouse as the file STORY says (see Story.swift).
#   APP     what build.sh made            OUT   a folder for this and other stories (the disks are made in it); NAME: a new name every time
#   DISK    drop (three folders with files that the Mac does not see), problems, mixed, hollow ... hollow4 (see mk*.py), healthy: -
#   ANSWER=no   the password is refused (it is asked for by a stand-in, ask.py)
# Nothing is read of the real disks but their names, and nothing is written to them.  The window is on the screen for as long as the story goes.
# What came of it: OUT/NAME/output.txt and pics.  The last line says how much was wrong.
H=${0:A:h}; D=${H:h}; A=$1; T=$2; O=$2/$3; I=${5:-drop}
[[ $T == /* && -x $A/Contents/MacOS/ExFATDoctor && -f $4 ]] || { echo "story.sh APP OUT NAME STORY [DISK]   (OUT: a whole path)"; exit 2 }
[[ -e $O ]] && { echo "there already: $O"; exit 2 }
mkdir -p $T; cd /
[[ -d $T/img ]] || { /usr/bin/python3 -I -B $D/mk.py $T && /usr/bin/python3 -I -B $D/mk_mine.py $T && /usr/bin/python3 -I -B $D/mk_mixed.py $T $D && /usr/bin/python3 -I -B $D/mk_hollow.py $T $D } || exit 1
mkdir -p $O/home/Library $O/pics $O/Volumes $O/reports "$O/Volumes/新盘"
cp -Rp $T/shown/$I "$O/Volumes/素材盘"
echo "${ANSWER:-yes}" > $O/home/answer.txt
printf '%s\t/dev/disk97s1\t%s\tAAAAAAAA-1111-4111-8111-AAAAAAAAAAAA\texfat\t17985402044416\t17880544444416\t素材盘\n' "$O/Volumes/素材盘" "$T/img/$I.vimg" > $O/table.tsv
printf '%s\t/dev/disk95s1\t-\tCCCCCCCC-3333-4333-8333-CCCCCCCCCCCC\thfs\t24000000000000\t8000000000000\t新盘\n' "$O/Volumes/新盘" >> $O/table.tsv
echo locked > $O/faults.txt
for k in "$O/Volumes/素材盘"/*(/N:t); do
  case $k in Win[0-9]|Win|Cam[0-9]|Wedding|Album|Empty*) [[ -z $(ls -A "$O/Volumes/素材盘/$k") && $I/$k != hollow/Empty00 ]] && echo "refuse 22 $O/Volumes/素材盘/$k" >> $O/faults.txt;; esac
done
cp $4 $O/story.txt
env CFFIXED_USER_HOME=$O/home HOME=$O/home VM_TABLE=$O/table.tsv VM_FAULTS=$O/faults.txt ASK=$D/ask.py VM_LIB=$D/vm.dylib DYLD_INSERT_LIBRARIES=$D/vm.dylib \
  EXFATDOCTOR_SNAPSHOT=$O/pics EXFATDOCTOR_SELECT=素材盘 EXFATDOCTOR_REPORTS=$O/reports EXFATDOCTOR_STORY=$O/story.txt \
  $A/Contents/MacOS/ExFATDoctor 2>&1 | tee $O/output.txt
