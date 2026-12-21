#!/bin/zsh
# b43_rest.sh BINARY OUTDIR : real images torn off in the middle of a copy, each case in its own run
cd /; E=$1; O=$2; mkdir -p $O; S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; R=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/audit2/review/tests
export EXE_UNDER_TEST=$E EXE=$E TDIR=$S/me_pow; mkdir -p $TDIR/tests
for fs in HFS+J APFS; do for w in small big beside elsewhere; do
  t=$SECONDS; perl -e 'alarm 900; exec @ARGV' /usr/bin/python3 -I -B $R/b43_real_detach.py $w $fs > $O/b43_${fs}_$w.out 2>&1; r=$?
  echo "$(date +%T) b43 $fs $w $(( SECONDS - t ))s rc=$r | $(grep -h 'right in the copy' $O/b43_${fs}_$w.out | sed 's/.*right in the copy/right in the copy/' | cut -c1-60 | tr '\n' ';')" >> $O/progress.txt
done; done
echo "B43 DONE" >> $O/progress.txt
