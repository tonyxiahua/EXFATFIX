#!/bin/zsh
# long_final.sh BINARY OUTDIR LANE : the long tests with the final version, one after the other.  LANE: images (real disk images, pulled out or cut off) or plain
cd /
E=$1; O=$2; mkdir -p $O
T=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211; M=$T/fix2/mine; S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; R=$T/audit2/review/tests
export EXE_UNDER_TEST=$E EXE=$E
one() {   # NAME LIMIT SCRIPT [args…]
  local n=$1 l=$2; shift 2; local t=$SECONDS
  perl -e 'alarm shift; exec @ARGV' $l /usr/bin/python3 -I -B $@ > $O/$n.out 2>&1; local r=$?
  echo "$(date +%T) $n $(( SECONDS - t ))s rc=$r$(grep -q 'No space left' $O/$n.out && echo '  NO ROOM')" >> $O/progress.txt
  # the room on the disk in memory is given back at once (names stay, contents go)
  if [[ ${CASE_BASE:-} == $S/me_ram/long ]]; then /usr/bin/python3 -I $S/empty_files.py $S/me_ram/long > /dev/null 2>&1; mv $S/me_ram/long $S/me_ram/long_${n}_$(date +%H%M%S); mkdir -p $S/me_ram/long/new; fi
}
if [[ $3 == images ]]; then
  export TDIR=$S/me_pow SRC_BASE=$S/me_pow/tests; mkdir -p $TDIR/tests
  one b43_hfs 900 $R/b43_real_detach.py all HFS+J; one b43_apfs 900 $R/b43_real_detach.py all APFS
  one x01_hfs 900 $R/x01_powercut.py HFS+J 8; one x01_apfs 900 $R/x01_powercut.py APFS 6
  one x02_hfs_big 900 $R/x02_powercut_slow.py HFS+J 4 big; one x02_apfs_big 900 $R/x02_powercut_slow.py APFS 4 big
  one x03_hfs 1200 $R/x03_pull_log_elsewhere.py HFS+J 6 600 200000; one x03_apfs 1200 $R/x03_pull_log_elsewhere.py APFS 5 600 200000
  one r01_full_progress 600 $R/r01_full_progress.py
  one r07_hfs 1500 $M/rv2/proofs/reader/r07_power_cut.py HFS+J; one r07_apfs 1500 $M/rv2/proofs/reader/r07_power_cut.py APFS
  one m1 900 $M/media/m1.py $E $S/me_pow/m1_$$
else
  :
  export CASE_BASE=$S/me_ram/long; mkdir -p $CASE_BASE/new
  C=$M/t_cases/new
  one n20_kill 900 $C/n20_random_kills.py 9 12 1; one n20_term 900 $C/n20_random_kills.py 15 12 1
  one n42 1500 $C/n42_chaos.py 20 1 4; one n34 600 $C/n34_memory.py; one n34b 600 $C/n34b_memory_json.py; one n09 600 $C/n09_close.py; one n43 600 $C/n43_folder_gone.py
  one n12 1800 $C/n12_stop_hanging_read.py
  one r38 1800 $M/rv2/proofs/reader/r38_long_unreadable.py
  for c in c05b c12 c13 x01 x02 x05 x07; do one ck_$c 600 $M/ck/cases/$c.py; done
  for c in s01_own s03_high; do one y_$c 900 $T/fix2/structure/tests/$c.py; done
  zsh $M/ck/rerun_macos.sh $E $O/macos f16b f17 f27 f31
  one t17 900 $T/audit2/cases/old/tests/t17_bigmanifest.py
  CASE_BASE=$O/n50_base; mkdir -p $CASE_BASE/new; one n50 1800 $C/n50_over_4gb.py
fi
echo "$(date +%T) LANE $3 DONE" >> $O/progress.txt
