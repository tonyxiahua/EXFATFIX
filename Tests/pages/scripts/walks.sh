#!/bin/zsh
# walks.sh OUT FROM TO [LANES] : random walks with the numbers FROM..TO (x_walk_N): somebody presses, pulls out, renames, erases and closes whatever comes to
# hand, and after every step what the page says is held against what is really on the disks.  The same number always does the same.
#   PKG=FOLDER  the project, or a copy of it (else the project itself);  SCRATCH=FOLDER  for the files of the build;  NOBUILD=1  with the programs that are in OUT/bin already
# A walk that ends with the app being closed goes on with "again".  Prints those with something wrong; everything else is in OUT.
D=${0:A:h}; B=${SCRATCH:-${${TMPDIR:-/private/tmp}%/}/exfatdoctor_tests}/pages_walk
[[ $1 == /Volumes/* && -n $3 ]] || { echo "walks.sh OUT FROM TO [LANES]   (OUT: a whole path, in /Volumes)"; exit 2 }
O=$1; integer a=$2 z=$3 lanes=${4:-6} k
mkdir -p $O/bin; cd /
if [[ -z $NOBUILD ]]; then
  zsh $D/build.sh ${PKG:=/Volumes/Rescue/_rescue_work/ExFATDoctor} $B > $O/build.txt 2>&1
  grep -q "^Build complete" $O/build.txt || { cat $O/build.txt; exit 1 }
  cp -p $B/build/release/PageTest $B/build/release/exfat-doctor $O/bin/
fi
[[ -d $O/img ]] || { /usr/bin/python3 -I -B $D/mk.py $O && /usr/bin/python3 -I -B $D/mk_mine.py $O && /usr/bin/python3 -I -B $D/mk_mixed.py $O $D } > $O/made.txt || exit 1
lane() {
  integer n c; local t f
  for (( n = a + $1; n <= z; n += lanes )); do
    t=x_walk_$n; f=$O/$t.txt
    [[ -e $O/$t ]] && { echo "$t: there already"; continue }
    BIN=$O/bin nice -n 5 zsh $D/run.sh $O $t > $f 2>&1
    c=0
    while grep -q '"go":true' $O/$t/walk.json 2>/dev/null && (( c++ < 8 )); do BIN=$O/bin nice -n 5 zsh $D/run.sh $O $t again >> $f 2>&1; done
    echo "$t: $(grep -c WRONG $f) wrong, $(grep -c '^-- ' $f) steps, $(tail -1 $f)"
  done
}
for (( k = 0; k < lanes; k++ )); do lane $k > $O/lane_$k.log & done
wait
cat $O/lane_*.log > $O/sums.txt
echo "$(wc -l < $O/sums.txt | tr -d ' ') walks, with something wrong: $(grep -vc ': 0 wrong' $O/sums.txt)"
grep -v ': 0 wrong' $O/sums.txt
exit 0
