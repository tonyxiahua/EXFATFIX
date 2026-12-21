#!/bin/sh
# images.sh on|off : creates and attaches my four test images (below the scratchpad), or detaches them  (SIZE=2500m for a complete run of r1_during.py)
P=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/me_mac; mkdir -p $P/img
on() { n=$1; fs=$2; [ -f $P/img/$n.sparseimage ] || hdiutil create -size ${SIZE:-900m} -type SPARSE -fs "$fs" -volname "t_$n" -nospotlight $P/img/$n.sparseimage >/dev/null; mkdir -p $P/mnt/$n; mount | grep -q " on $P/mnt/$n " || hdiutil attach -nobrowse -noautofsck -mountpoint $P/mnt/$n $P/img/$n.sparseimage 2>/dev/null | tail -1; }
if [ "$1" = on ]; then on apfs APFS; on apfscs "Case-sensitive APFS"; on hfs "HFS+J"; on hfsx "Case-sensitive HFS+"
else for n in apfs apfscs hfs hfsx; do d=$(mount | grep " on $P/mnt/$n " | cut -d' ' -f1); [ -n "$d" ] && hdiutil detach $d 2>&1 | tail -1; done; fi
mount | grep "$P" | cut -d' ' -f1-3; df -k /System/Volumes/Data | tail -1
