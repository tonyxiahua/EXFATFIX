#!/bin/zsh
# fresh images, then the tests of the four disk formats with the release build
M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad
cd /; zsh $M/mac/renew.sh 2500m; mkdir -p $S/me_mac/t; zsh $M/mac/rest.sh $M/bin/mg_17d_rel $M/out_rest_17r
echo MAC DONE
