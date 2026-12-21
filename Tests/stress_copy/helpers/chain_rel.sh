#!/bin/zsh
# after the rounds with the Debug build: the same machine with the build as it is made for use
M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine
until grep -q "ROUNDS DONE" $M/machine/rounds_17d_b.txt; do sleep 5; done
cd / && XD_VERSION=_17r zsh $M/machine/rounds.sh $M/machine/rounds_17r.txt 8 "mix 10801 13201" "dmg 3601 4801" "calm 6801 8001" "real 481 721"
