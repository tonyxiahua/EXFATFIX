#!/bin/zsh
# everything that my tests left on the internal disk goes into the one folder on Rescue that the user can delete; a file is taken away here only after
# its copy was read back and is the same.  What stays: the memory disks, st15 (results), and what the arguments name.
S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; M=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine
G=/Volumes/Rescue/_rescue_work/可以删的测试文件_20261212/内置盘上的; cd /; mkdir -p $G/过程记录
for d in $(find $S -mindepth 1 -maxdepth 1 -type d | sort); do
  n=${d:t}
  case $n in me_ram|me_ram2|st15) continue;; esac
  if [[ " $* " == *" $n "* ]]; then continue; fi
  if mount | grep -q " on $d"; then echo "$n holds a mounted disk: left" >> $G/过程记录/progress.txt; continue; fi
  chflags -R nouchg $d 2>/dev/null; chmod -R u+rwX $d 2>/dev/null; chgrp -R staff $d 2>/dev/null
  t=$G/$n; k=1; while [[ -e $t ]]; do k=$((k+1)); t=$G/${n}_$k; done
  /usr/bin/python3 -I $M/mac/mvdir.py $d $t > $G/过程记录/$n.txt 2>&1
  if [[ -n $(find $d -type f 2>/dev/null | head -1) ]]; then /usr/bin/python3 -I $M/mac/pack_sparse.py pack $d $t.pack >> $G/过程记录/$n.txt 2>&1; fi
  echo "$n $(date +%T) $(df -m / | tail -1 | awk '{print $4}') MB free; left: $(find $d -type f 2>/dev/null | wc -l | tr -d ' ')" >> $G/过程记录/progress.txt
done
echo "ALL MOVED $(date +%T)" >> $G/过程记录/progress.txt
