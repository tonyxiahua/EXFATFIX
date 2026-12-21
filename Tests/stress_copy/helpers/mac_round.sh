#!/bin/zsh
# fresh images, then the tests of the four disk formats with the release build
M=${EXFAT_STRESS_HOME:?}; S=${EXFAT_TEST_SCRATCH:?}
cd /; zsh $M/mac/renew.sh 2500m; mkdir -p $S/me_mac/t; zsh $M/mac/rest.sh $M/bin/mg_17d_rel $M/out_rest_17r
echo MAC DONE
