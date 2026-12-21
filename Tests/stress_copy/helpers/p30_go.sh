#!/bin/zsh
# takes the sources of ed_19 anew, applies the named patches in a copy, builds
S=${EXFAT_TEST_SCRATCH:?}; M=${EXFAT_STRESS_HOME:?}
cd /
rsync -a --delete $M/src_ed20b/Sources/ $S/p26b_try/Sources/ || exit 1
for p in $@; do /usr/bin/python3 -I $M/patch/$p.py $S/p26b_try > $S/p26b_try.log || { cat $S/p26b_try.log; exit 1; }; done
zsh $S/bt.sh $S/p26b_try $S/build_p26b
