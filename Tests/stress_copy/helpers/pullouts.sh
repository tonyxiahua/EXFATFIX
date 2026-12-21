#!/bin/zsh
# pullouts.sh BINARY NAME : real pull-outs of an image in the middle of a copy, one after the other
S=${EXFAT_TEST_SCRATCH:?}; M=${EXFAT_STRESS_HOME:?}; B=$1; N=$2
cd /
for fs in HFS+ APFS; do
  n=${N}_${fs%+}
  echo "== $fs $(date +%T)"
  DELAY=70 /usr/bin/python3 -I -u $M/outage/real_sw.py $M/outage/runs/$n $S/me_outage/$n $fs -- $B copy {src} {dst} --log {log} --tag t --verify --speed full 2>&1 | tail -25
done
echo "PULLOUTS DONE $(date +%T)"
