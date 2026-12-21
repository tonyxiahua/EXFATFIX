#!/bin/zsh
# takes P's sources anew, applies the patches in a copy, builds
S=${EXFAT_TEST_SCRATCH:?}; M=${EXFAT_STRESS_HOME:?}
cd /
rsync -a --delete $M/src_ed17/Sources/ $S/p26b_try/Sources/ || exit 1
for p in p26b_calls p26b_copier $@; do /usr/bin/python3 -I $M/patch/$p.py $S/p26b_try > $S/p26b_try.log || { cat $S/p26b_try.log; exit 1; }; done
zsh $S/bt.sh $S/p26b_try $S/build_p26b
