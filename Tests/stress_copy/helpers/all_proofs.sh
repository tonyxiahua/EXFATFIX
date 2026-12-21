#!/bin/zsh
# all_proofs.sh BINARY OUTDIR JOBS : every proof of the second review and of its counter-checks, without the random players
BIN=$1; OUT=$2; J=$3; M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine; H=$M/rv2/proofs
cd /
l=()
for f in $H/reader/r*.py; do n=${f:t:r}; case $n in r20*|r24*|r25*|r28*|r34*|r07_power_cut|r38*|make*) ;; *) l+=reader/$n;; esac; done
for f in $H/machine/m*.py; do l+=machine/${f:t:r}; done
for f in $H/lists/*.py; do n=${f:t:r}; case $n in c|lib|h04*|w02_trash_ssd|x02*|own*) ;; *) l+=lists/$n;; esac; done
for f in $H/machine_check/mine/*.py; do n=${f:t:r}; case $n in k|exfat_numbers*) ;; *) l+=machine_check/mine/$n;; esac; done
for f in $H/lists_check/mine/*.py; do n=${f:t:r}; case $n in p01_new_probe|lib) ;; *) l+=lists_check/mine/$n;; esac; done
for f in $H/reader_check/x*.py; do l+=reader_check/${f:t:r}; done
print "${#l} scripts"
zsh $H/run.sh $BIN $OUT $J 1500 $l
