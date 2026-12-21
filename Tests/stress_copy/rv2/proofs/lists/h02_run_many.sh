#!/bin/zsh
# h02_run_many.sh EXE NAME : copy --verify of the 300 000 small files, then verify alone, then the same copy again; time and memory
R=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/review2; H=$R/lists/t/h01; E=$R/$1; N=$2
cd /
[ -e $H/$N ] && { echo "exists: $H/$N"; exit 1 }
mkdir $H/$N
for step in first verify again; do
  case $step in
    first|again) a=(copy $H/src $H/$N/dst --log $H/$N/log --tag copy --speed full --verify) ;;
    verify) a=(verify $H/$N/dst --log $H/$N/log --tag copy) ;;
  esac
  echo "== $N $step $(date +%T)"
  nice -n 10 /usr/bin/time -l $E $a > $H/$N/$step.out 2> $H/$N/$step.err; echo "rc $?"
  tail -2 $H/$N/$step.out | cut -c1-400; egrep "real|maximum resident|peak memory" $H/$N/$step.err
done
echo "== $N ready $(date +%T)"
ls -l $H/$N/log | awk '{print $5, $9}'
