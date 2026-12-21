#!/bin/zsh
# lives_all.sh BINARY OUT FROM PER : r20 r24 r25 r28 on HFS+ in memory
cd /; M=${EXFAT_STRESS_HOME:?}; S=${EXFAT_TEST_SCRATCH:?}
for x in "r20_random_life r20b" "r24_random_life2 r24b" "r25_random_live r25b" "r28_random_exfat r28b" "r25_random_live r25c copy" "r28_random_exfat r28c zone"; do
  set -- ${=x} ; a=$1; b=$2; shift 2
  zsh $M/rv2/proofs/lives.sh $BINARY $OUT $S/me_ram2/rl $a $FROM $PER 10 $b $@ hfs
done
echo LIVES DONE
