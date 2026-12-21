#!/bin/zsh
# after the rounds with the Debug build: the same machine with the build as it is made for use
M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine
until grep -q "ROUNDS DONE" $M/machine/rounds_17d_b.txt; do sleep 5; done
cd / && XD_VERSION=_18r zsh $M/machine/rounds.sh $M/machine/rounds_18r.txt 8 "mix 10801 13201" "dmg 3601 4201" "calm 6801 8001" "mix 13201 14401" "dmg 4201 4801" "real 481 721"
