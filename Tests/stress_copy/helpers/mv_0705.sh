#!/bin/zsh
# packs finished folders with 16 TiB images (holes) into one file each on Rescue
S=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad; T=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211; M=$T/fix2/mine; D=$T/scratch_moved/night_1212
cd /
for n in st_r17d_rel st_r17d; do
  chflags -R nouchg $S/$n 2>/dev/null; chmod -R u+rwX $S/$n 2>/dev/null
  /usr/bin/python3 -I $M/mac/pack_sparse.py pack $S/$n $D/$n.pack >> $D/progress_$n.txt 2>&1
  echo "$n packed $(date +%T) $(df -m / | tail -1 | awk '{print $4}') MB free" >> $D/progress.txt
done
mv $S/st15/timg_17r $S/timg_17r && /usr/bin/python3 -I $M/mac/pack_sparse.py pack $S/timg_17r $D/timg_17r.pack >> $D/progress_timg.txt 2>&1
echo PACKED 0705 >> $D/progress.txt
